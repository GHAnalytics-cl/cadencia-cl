"""Recorrido local del escritor, autocorrección y juicio sin red ni claves API."""
import asyncio
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parents[1]


def modulo(nombre):
    spec = importlib.util.spec_from_file_location(nombre, RAIZ / "scripts" / f"{nombre}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ev = modulo("eval_skill")
ab = modulo("juicio_ciego_ab")
PAUTA = {
    "id": "laguna", "categoria": "reportaje_datos",
    "system": "Escribe para lectores de Chile.",
    "user": "Escribe un cuerpo de 8 a 12 palabras. El informe registra 100 hectáreas de agua en abril.",
    "restricciones": {"min_palabras": 6, "max_palabras": 16, "hechos_obligatorios": ["100 hectáreas"]},
    "evidencia": {"hechos": [{"id": "lago", "fuente": "tabla", "capas": ["titulo"],
                              "evitar": ["100 litros"]}]},
    "comprension": [{"pregunta": "¿Qué registra?", "respuesta": "CLAVE_SOLO_JUEZ"}],
}
PIEZA = {
    "cuerpo": "El informe registra 100 hectáreas de agua en abril.",
    "titulo": "El agua cubre 100 hectáreas",
    "bajada": "El informe de abril da cuenta de la superficie.",
    "grafico": "Superficie en abril según el informe.",
    "resumen": "En abril había 100 hectáreas de agua.\nEl informe mide superficie.",
}


def test_router_y_contrato():
    _, ref = ev.cargar_skill_para_prompt("segmentado", None, ev.SKILL_DIR_DEFECTO, PAUTA)
    assert ref == "references/reportaje_datos.md"
    fila = ev.separar_salida(PAUTA, json.dumps(PIEZA))
    assert fila["output"] == PIEZA["cuerpo"]
    assert json.loads(ev._texto_fila(PAUTA, fila)) == PIEZA
    assert ev.separar_salida({"categoria": "reportaje"}, "Solo texto.") == {"output": "Solo texto."}
    assert ab._texto_ciego(fila, "reportaje") == PIEZA["cuerpo"]


@pytest.mark.parametrize("texto", [
    "cuerpo sin JSON", "[]", "{}", json.dumps({**PIEZA, "resumen": []}),
    json.dumps({**PIEZA, "grafico": " "}), json.dumps({**PIEZA, "extra": "sí"}),
    '{"bajada":"duplicada",' + json.dumps(PIEZA)[1:],
])
def test_error_formato_no_puntua_como_prosa(texto):
    assert ev.separar_salida(PAUTA, texto)["error_formato"]
    r = ev.revisar_salida(SimpleNamespace(revisar=lambda: None), PAUTA, texto)
    assert r["veredicto"] == "CORREGIR" and r["bloqueantes"] == ["json_capas_invalido"]
    assert r["palabras"] == 0 and r["slop"] is None


def test_prioridad_de_fidelidad_y_capas(monkeypatch):
    malo = json.dumps({**PIEZA, "titulo": "El agua cubre 100 litros"})
    correcto = json.dumps(PIEZA)
    respuestas = iter(["inválido", malo, correcto, malo])
    recibidos = []

    async def responder(client, api, key, modelo, msgs, *args):
        assert ev.CONTRATO_DATOS in msgs[0]["content"]
        assert "CLAVE_SOLO_JUEZ" not in str(msgs)
        return next(respuestas)

    def revisar(texto, **opciones):
        assert texto == PIEZA["cuerpo"]
        assert opciones["evidencia"] == PAUTA["evidencia"]
        assert opciones["min_palabras"] == 8 and opciones["max_palabras"] == 12
        recibidos.append(opciones["capas"])
        error = "litros" in opciones["capas"]["titulo"]
        return {
            "nota": 99 if error else 82, "palabras": 9, "veredicto": "CORREGIR",
            "problemas": [], "bloqueantes": [], "alertas_fidelidad": [{"tipo": "unidad"}] if error else [],
        }

    monkeypatch.setattr(ev, "llamar", responder)
    rv = SimpleNamespace(revisar=revisar, _imprimir=lambda r: print(r["nota"]))
    args = SimpleNamespace(
        modo_skill="segmentado", skill=None, skill_dir=ev.SKILL_DIR_DEFECTO,
        concurrencia=1, rondas=3, solo_reprobados=True, api_base="", modelo="", max_tokens=100, temperature=0,
    )
    s = asyncio.run(ev.generar(args, [PAUTA], rv, ""))["laguna"]
    assert s["rondas"] == ["inválido", malo, correcto, malo]
    assert s["titulo"] == PIEZA["titulo"] and s["resumen"] == PIEZA["resumen"]
    assert len(recibidos) == 3 and set(recibidos[0]) == set(ev.CAPAS)


def test_puntuar_real_con_evidencia(monkeypatch, tmp_path):
    fila = ev.separar_salida(PAUTA, json.dumps({**PIEZA, "titulo": "100 litros"}))
    (tmp_path / "p").write_text(json.dumps(PAUTA))
    (tmp_path / "s").write_text(json.dumps({"id": PAUTA["id"], **fila}))
    monkeypatch.setattr(sys, "argv", [
        "eval_skill.py", "--puntuar", str(tmp_path / "s"), "--prompts", str(tmp_path / "p"),
        "--etiqueta", str(tmp_path),
    ])
    ev.main()
    f = json.loads((tmp_path / "resultado.json").read_text())["filas"][0]
    assert f["palabras"] == 9 and f["cumple_largo"] and f["hechos"] == 1
    assert f["fidelidad"] >= 1 and f["estado_fidelidad"] == "pendiente"


def test_juez_recibe_las_capas_sin_metadatos_y_desbaraja_aciertos(monkeypatch, tmp_path):
    monkeypatch.setattr(ab, "DIR", tmp_path)
    (tmp_path / "p").write_text(json.dumps(PAUTA))
    for lado in ("x", "y"):
        fila = ev.separar_salida(PAUTA, json.dumps({**PIEZA, "titulo": lado}))
        (tmp_path / lado).write_text(json.dumps({"id": PAUTA["id"], "modelo": "SECRETO", **fila}))
    args = SimpleNamespace(prompts=[tmp_path / "p"], x=tmp_path / "x", y=tmp_path / "y", semilla=2, nombre="exp")
    ab.preparar(args)
    item = json.loads((tmp_path / "exp_paquete.jsonl").read_text())
    assert item["rubrica_escenario"]["escenario"] == "reportaje_datos"
    assert item["comprension"] == PAUTA["comprension"]
    assert set(item["A"]) == set(PIEZA) and "SECRETO" not in str(item)
    veredicto = {"id": PAUTA["id"], "ganador": "A", "comprension_A": [True], "comprension_B": [False]}
    ruta = tmp_path / "exp_veredictos.jsonl"
    ruta.write_text(json.dumps(veredicto))
    ab.resolver(args)
    medicion = json.loads((tmp_path / "exp_resultado.json").read_text())["comprension_juez"]
    assert medicion["aciertos"] == {item["A"]["titulo"]: 1, item["B"]["titulo"]: 0}
    ruta.write_text(json.dumps({**veredicto, "comprension_B": ["sí"]}))
    with pytest.raises(ValueError, match="comprension_B"):
        ab.resolver(args)


def test_balance_por_dominio_y_falta_de_un_lado(monkeypatch, tmp_path):
    monkeypatch.setattr(ab, "DIR", tmp_path)
    prompts = [{**PAUTA, "id": str(i), "dominio": str(i // 4)} for i in range(8)]
    for nombre, filas in (("p", prompts), ("x", prompts), ("y", prompts[:-1])):
        (tmp_path / nombre).write_text("".join(json.dumps(fila) + "\n" for fila in filas))
    args = SimpleNamespace(prompts=[tmp_path / "p"], x=tmp_path / "x", y=tmp_path / "y", semilla=7, nombre="exp")
    with pytest.raises(ValueError, match="falta una salida"):
        ab.preparar(args)
    (tmp_path / "y").write_text((tmp_path / "x").read_text())
    ab.preparar(args)
    clave = json.loads((tmp_path / "exp_clave.json").read_text())["clave"]
    for inicio in (0, 4):
        assert sum(clave[str(i)]["A"] == "x" for i in range(inicio, inicio + 4)) == 2
