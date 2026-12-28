"""Contrastes por pieza y segunda lectura desde las interfaces distribuidas."""
import json

import pytest

from cadencia_cl import mcp_server as mcp, revisar_cli

rv = revisar_cli._cargar_revisor()


@pytest.mark.parametrize("fuente,fiel,error", [
    ("La concesión permite retirar 80 toneladas de arena al mes.",
     "La concesión permite retirar 80 toneladas mensuales de arena.",
     "La concesión permite retirar 80 toneladas diarias de arena."),
    ("El permiso regirá a fines de abril.", "El permiso regirá a finales de abril.",
     "El permiso regirá a comienzos de abril."),
    ("La norma se aprobó en marzo y se publicó en agosto.",
     "La norma se publicó en agosto.", "La norma se publicó en marzo."),
    ("El plazo vence 15 días después de la firma del acuerdo.",
     "El plazo vence 15 días después de la firma.", "El plazo vence 15 días después de la publicación."),
    ("La ruta tiene 53 kilómetros.", "La ruta tiene 53 km.", "La ruta tiene 53 metros."),
])
def test_contrastes_por_pieza(fuente, fiel, error):
    capas = dict.fromkeys(("titulo", "bajada", "grafico", "resumen"), fiel)
    r = rv.revisar(fiel, genero="reportaje_datos", pauta=fuente, capas=capas)
    assert not r["alertas_fidelidad"]
    for capa in capas:
        malo = rv.revisar(fiel, genero="reportaje_datos", pauta=fuente, capas={**capas, capa: error})
        assert {a["capa"] for a in malo["alertas_fidelidad"]} == {capa}
        assert malo["veredicto"] == "CORREGIR" and malo["nota"] == r["nota"]


def test_cotejo_cli_mcp(tmp_path, capsys):
    texto = "El servicio recibió los reclamos."
    ruta = tmp_path / "fuente.txt"
    ruta.write_text(texto)
    assert revisar_cli.cotejo_main([str(ruta), "--pauta", str(ruta)]) == 0
    args = dict(texto=texto, pauta=texto)
    r = mcp.ejecutar_herramienta("preparar_cotejo", args)
    assert r == json.loads(capsys.readouterr().out)
    d = r["modelo_dictamen"]
    d["lecturas"][0].update(veredicto="respaldada", citas=[texto], razon="Reproduce la fuente.")
    args["dictamen"] = d
    assert mcp.ejecutar_herramienta("validar_cotejo", args)["estado"] == "sin_objeciones"
    with pytest.raises(ValueError):
        mcp.ejecutar_herramienta("validar_cotejo", {**args, "texto": texto + " Otra frase."})


def test_pasaje_dominante_con_documentos_secundarios():
    fuente = ("Abrió la reunión la directora. Intervino el secretario. Quedó registro en acta.\n"
              "El canal municipal del valle transporta 38 litros por segundo durante el verano.\n"
              "Los vecinos recibirán el informe. Se publicará en el sitio municipal.")
    fiel = "Durante el verano el canal municipal del valle lleva 38 litros por segundo."
    error = fiel.replace("segundo", "minuto")
    assert not list(rv._contrastar_oraciones(fiel, fuente, "resumen"))
    assert list(rv._contrastar_oraciones(error, fuente, "resumen"))[0]["tipo"] == "posible_cambio_unidad"


def test_precision_de_fechas_y_limites():
    assert rv._misma_fecha("5 de mayo de 2025", "mayo")
    assert rv._misma_fecha("2025", "mayo de 2025")
    assert not rv._misma_fecha("15 de mayo de 2025", "5 de mayo de 2025")
    assert not rv._misma_fecha("abril de 2025", "mayo de 2025")
    assert not rv._misma_fecha("mayo de 2024", "mayo de 2025")


def test_cambio_de_universo_con_antecedente():
    pauta = ("El centro consultó a socios de su biblioteca. "
             "El 73% de ellos prefiere reservar libros por internet.")
    fiel = "El 73% de los socios consultados prefiere reservar libros por internet."
    error = "El 73% de la población prefiere reservar libros por internet."
    assert not list(rv._contrastar_oraciones(fiel, pauta, "titulo"))
    alerta, = rv._contrastar_oraciones(error, pauta, "titulo")
    assert alerta["tipo"] == "posible_cambio_alcance"
    assert alerta["fuente"] == pauta


def test_lectura_no_confunde_redaccion_y_fuente():
    fuente = "La oficina regional informó que la matrícula aumentó 12 puntos porcentuales."
    texto = "La oficina regional informó que la matrícula aumentó un 12 por ciento."
    pedido = dict(texto=texto, pauta=fuente, genero="reportaje_datos")
    alertas = mcp.ejecutar_herramienta("verificar_pauta", pedido)
    assert alertas["veredicto_fidelidad"] == "REVISAR"
    assert alertas["alertas"][0]["fuente"] == fuente
    assert "unidad" in alertas["alertas"][0]["consejo"]


def test_por_ciento_es_unidad_y_no_cien_adicionales():
    assert not rv._numeros_en_palabras("El 12 por ciento.")
    assert [t[0] for t in rv._numeros_en_palabras("Doce por ciento.")] == ["12"]
    assert [t[0] for t in rv._numeros_en_palabras("Lo vendió por ciento veinte pesos.")] == ["120"]
    assert not rv.revisar("La asistencia subió un 12 por ciento.", pauta="La asistencia subió un 12%.",
                          genero="reportaje_datos")["alertas_fidelidad"]


@pytest.mark.parametrize("fuente,fiel,error", [
    ("El plazo de reclamo será de 20 días hábiles.", "El reclamo tiene un plazo de 20 días hábiles.",
     "El reclamo tiene un plazo de 20 días corridos."),
    ("La sanción máxima es de 45 unidades de fomento.", "La sanción máxima es de 45 UF.",
     "La sanción máxima es de 45 UTM."),
    ("El terminal de buses inició las pruebas en junio. El cobro de pasajes empezó en agosto.",
     "Los usuarios del terminal de buses empezaron a pagar en agosto.",
     "Los usuarios del terminal de buses empezaron a pagar en junio."),
    ("El centro aprobó el traspaso de fondos.", "El centro autorizó el traspaso de fondos.",
     "El centro efectuó el traspaso de fondos."),
    ("En la zona sur, el apoyo al proyecto llegó al 61%. En la comuna en su conjunto fue del 35%.",
     "El apoyo al proyecto llegó al 61% en la zona sur.",
     "El apoyo al proyecto llegó al 61% en la comuna en su conjunto."),
])
def test_contrastes_con_contexto(fuente, fiel, error):
    assert not list(rv._contrastar_oraciones(fiel, fuente, "resumen"))
    assert list(rv._contrastar_oraciones(error, fuente, "resumen"))


@pytest.mark.parametrize("fuente,abreviada,otra", [
    ("1 unidad de fomento", "1 UF", "1 UTM"),
    ("1 unidad tributaria mensual", "1 UTM", "1 UF"),
    ("80 kilómetros por hora", "80 km por hora", "80 km por segundo"),
    ("500 metros cuadrados", "500 m cuadrados", "500 m lineales"),
])
def test_unidades_compuestas(fuente, abreviada, otra):
    assert not rv._cambio_unidad(rv.plegar(fuente), rv.plegar(abreviada))
    assert rv._cambio_unidad(rv.plegar(fuente), rv.plegar(otra))


def test_verbo_despues_de_cifra():
    assert not rv._cambio_unidad("23 dieron prioridad al permiso", "23 priorizaron el permiso")


@pytest.mark.parametrize("verbo", ["registró", "contabilizó", "anotó", "contó", "notificó"])
def test_predicado_trasladado_a_otro_actor(verbo):
    original = f"El hospital {verbo} 25 ingresos durante marzo."
    fuente = original + " El municipio preparó el operativo de invierno."
    frase = original.replace("hospital", "municipio")
    alerta, = rv._contrastar_oraciones(frase, fuente, "titulo")
    assert alerta["tipo"] == "posible_cambio_atribucion" and alerta["fuente"] == original
    assert not list(rv._contrastar_oraciones(frase, fuente + " " + frase, "titulo"))


def test_atribucion_con_fuente_larga_y_sinonimo():
    pauta = ("El acta quedó registrada. La sesión terminó temprano. Los asistentes salieron. "
             "El informe fue publicado. La mesa recibió cartas. El municipio pagó la obra. "
             "La universidad donó los planos. La municipalidad recibió la cuenta.")
    alerta, = rv._contrastar_oraciones("La universidad pagó la obra.", pauta, "titulo")
    assert alerta["tipo"] == "posible_cambio_atribucion"
    assert not list(rv._contrastar_oraciones("La municipalidad pagó la obra.", pauta, "titulo"))


def test_perifrasis_negada():
    pauta = "La comisión no ha podido descartar una falla del motor de la lancha."
    fiel = "La comisión aún no ha descartado una falla del motor de la lancha."
    assert not list(rv._contrastar_oraciones(fiel, pauta, "bajada"))
    assert list(rv._contrastar_oraciones(fiel.replace("aún no", "ya"), pauta, "bajada"))


@pytest.mark.parametrize("separador", [" ", "\n"])
def test_pasaje_entre_fuentes_ajenas(separador):
    pauta = separador.join([
        "La pesca terminó el martes. Se cerró el muelle.",
        "El viaje de estudios a la cordillera comenzó el lunes. El jueves tomaron muestras de nieve.",
        "La imprenta cambió de dueño. El barrio celebró su aniversario.",
    ])
    fiel = "Las muestras de nieve del viaje de estudios a la cordillera se recogieron el jueves."
    assert not list(rv._contrastar_oraciones(fiel, pauta, "bajada"))
    alerta, = rv._contrastar_oraciones(fiel.replace("jueves", "lunes"), pauta, "bajada")
    assert alerta["tipo"] == "posible_cambio_fecha"


@pytest.mark.parametrize("unidad,abreviada,otra", [
    ("km por hora", "km/h", "km/s"),
    ("m2", "m²", "m³"),
    ("m3", "m³", "m2"),
    ("km2", "km²", "m²"),
    ("m3/s", "m³/s", "m3/h"),
    ("litros por segundo", "L/s", "L/min"),
    ("metros cúbicos por segundo", "m³/s", "m³/h"),
    ("metros cuadrados", "m²", "m³"),
    ("kilómetros cuadrados", "km²", "m²"),
    ("metros por segundo", "m/s", "m/min"),
    ("kilogramos al día", "kg/día", "kg/mes"),
])
def test_tasas_y_dimensiones_abreviadas(unidad, abreviada, otra):
    def frase(u):
        return f"La medición llegó a 80 {u}."

    for a, b in [(unidad, abreviada), (abreviada, unidad)]:
        assert not rv.revisar(frase(a), genero="reportaje_datos", pauta=frase(b))["alertas_fidelidad"]
        alerta, = rv.revisar(frase(otra), genero="reportaje_datos", pauta=frase(b))["alertas_fidelidad"]
        assert alerta["tipo"] == "posible_cambio_unidad"


def test_peticiones_en_imperfecto():
    a = "En el comité, 23 pedían el permiso de feria."
    assert not list(rv._contrastar_oraciones(a.replace("pedían", "solicitaban"), a, "titulo"))


@pytest.mark.parametrize("extra,respaldo", [
    ("El municipio también registró 25 ingresos durante marzo.", True),
    ("Por su parte, el municipio registró 25 ingresos durante marzo.", True),
    ("Durante marzo, el municipio registró 25 ingresos.", True),
    ("En marzo el municipio registró 25 ingresos.", True),
    ("A su vez, el municipio registró 25 ingresos en marzo.", True),
    ("El municipio también registró 25 ingresos en marzo de 2025.", True),
    ("La universidad registró 25 ingresos en marzo.", False),
    ("El municipio no registró 25 ingresos durante marzo.", False),
    ("El municipio también registró 25 ingresos durante abril.", False),
    ("El municipio también registró 27 ingresos durante marzo.", False),
    ("", False),
])
def test_predicado_con_dos_actores_y_fecha(extra, respaldo):
    pauta = "El hospital registró 25 ingresos durante marzo. El municipio preparó el operativo de invierno. " + extra
    for periodo in ("en marzo", "durante marzo"):
        alertas = list(rv._contrastar_oraciones(f"El municipio registró 25 ingresos {periodo}.", pauta, "titulo"))
        assert [a["tipo"] for a in alertas] == ([] if respaldo else ["posible_cambio_atribucion"])


def test_dos_entidades_pagaron_la_misma_obra():
    pauta = ("El municipio pagó la obra de riego. En abril, la universidad pagó la obra de riego. "
             "La universidad donó los planos.")
    assert not list(rv._contrastar_oraciones("La universidad pagó la obra de riego.", pauta, "titulo"))


@pytest.mark.parametrize("opcion,valor", [
    ("--capas", '{"titulo":"El tren transportó 90 pasajeros.","titulo":"El tren transportó 19 pasajeros."}'),
    ("--evidencia", '{"hechos":[{"id":"anterior","id":"nuevo"}]}'),
])
def test_revisor_rechaza_claves_duplicadas(tmp_path, capsys, opcion, valor):
    texto, archivo = tmp_path / "cuerpo", tmp_path / "datos.json"
    texto.write_text("El tren transportó 19 pasajeros.", encoding="utf-8")
    archivo.write_text(valor, encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        rv.main([str(texto), "--genero", "reportaje_datos", "--pauta", str(texto), opcion, str(archivo)])
    assert error.value.code == 2
    assert "claves duplicadas" in capsys.readouterr().err


def test_revisor_json_sin_campos_ocultos():
    r = rv.revisar('{"texto":"Hay 90 pasajeros.","texto":"Hay 19 pasajeros."}', formato="json")
    assert r["veredicto"] == "CORREGIR"
    assert any(b["tipo"] == "json_invalido" for b in r["bloqueantes"])


@pytest.mark.parametrize("accion", ["pagó", "subió tarifas"])
def test_fecha_al_inicio_o_al_final_en_predicados_breves(accion):
    contexto = f"El hospital {accion} en marzo. El municipio preparó una visita."
    inicio = f"En marzo, el municipio {accion}."
    final = f"El municipio {accion} en marzo."
    for texto, fuente in [(inicio, final), (final, inicio)]:
        assert not list(rv._contrastar_oraciones(texto, contexto + " " + fuente, "titulo"))
        alerta, = rv._contrastar_oraciones(texto, contexto, "titulo")
        assert alerta["tipo"] == "posible_cambio_atribucion"


def test_dos_actores_con_el_mismo_dato_y_anios_distintos():
    pauta = ("El hospital registró 25 ingresos en marzo de 2025. "
             "El municipio también registró 25 ingresos en marzo de 2024.")
    texto = "El municipio registró 25 ingresos en marzo de 2025."
    assert list(rv._contrastar_oraciones(texto, pauta, "resumen"))
    assert not list(rv._contrastar_oraciones(texto.replace("2025", "2024"), pauta, "resumen"))
