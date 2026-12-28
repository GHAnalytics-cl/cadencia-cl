"""Pruebas de integración públicas (rv.revisar) para atribución de actores v8."""

import json
from pathlib import Path

import pytest

from cadencia_cl.revisar_cli import _cargar_revisor

rv = _cargar_revisor()
BASE = Path(__file__).resolve().parents[1] / "datos/eval/skill"


def _tipos_fidelidad(texto, pauta, **kw):
    r = rv.revisar(texto, genero="reportaje_datos", pauta=pauta, **kw)
    return r, sorted({a["tipo"] for a in r["alertas_fidelidad"]})


@pytest.mark.parametrize(
    "caso_id,pauta,correcto,incorrecto",
    [
        # 1. Actores intercambiados (misma oración: activa, pasiva, dos cláusulas, misma cabeza institucional)
        (
            "swap_misma_activa",
            "La municipalidad demandó a la constructora por atrasos en el puente.",
            "La municipalidad presentó una demanda contra la constructora por atrasos en el puente.",
            "La constructora demandó a la municipalidad por atrasos en el puente.",
        ),
        (
            "swap_misma_pasiva",
            "La Superintendencia del Medio Ambiente multó a la pesquera por descargas al estero.",
            "La pesquera fue multada por la Superintendencia del Medio Ambiente por descargas al estero.",
            "La Superintendencia del Medio Ambiente fue multada por la pesquera por descargas al estero.",
        ),
        (
            "swap_misma_acusacion",
            "El sindicato acusó a la gerencia de ocultar las cifras de accidentabilidad.",
            "El sindicato denunció a la gerencia por ocultar las cifras de accidentabilidad.",
            "La gerencia acusó al sindicato de ocultar las cifras de accidentabilidad.",
        ),
        (
            "swap_misma_revocacion",
            "La Corte de Apelaciones revocó el fallo del juzgado civil sobre el terreno.",
            "El fallo del juzgado civil sobre el terreno fue revocado por la Corte de Apelaciones.",
            "El juzgado civil revocó el fallo de la Corte de Apelaciones sobre el terreno.",
        ),
        (
            "swap_misma_entrega",
            "La universidad entregó el catastro de humedad a la municipalidad.",
            "La universidad remitió el catastro de humedad a la municipalidad.",
            "La municipalidad entregó el catastro de humedad a la universidad.",
        ),
        (
            "swap_dos_clausulas_mientras",
            "La junta de vecinos pidió instalar lomos de toro, mientras que la dirección de tránsito propuso semáforos.",
            "La dirección de tránsito propuso semáforos y la junta de vecinos pidió lomos de toro.",
            "La dirección de tránsito pidió instalar lomos de toro.",
        ),
        (
            "swap_dos_clausulas_y",
            "El Ministerio de Salud propuso ampliar los turnos y el Colegio Médico pidió contratar más especialistas.",
            "El Colegio Médico pidió contratar más especialistas, mientras que el Ministerio de Salud propuso ampliar los turnos.",
            "El Ministerio de Salud pidió contratar más especialistas.",
        ),
        (
            "swap_dos_ministerios",
            "El Ministerio de Salud informó que faltan camas críticas. El Ministerio de Educación anunció una consulta escolar.",
            "Según el Ministerio de Salud, faltan camas críticas.",
            "Según el Ministerio de Educación, faltan camas críticas.",
        ),
        (
            "swap_dos_direcciones",
            "La Dirección de Obras aprobó los planos del gimnasio. La Dirección de Tránsito cortó la avenida principal.",
            "Los planos del gimnasio los aprobó la Dirección de Obras.",
            "Los planos del gimnasio los aprobó la Dirección de Tránsito.",
        ),
        (
            "swap_personas_sin_cargo",
            "María Pérez sostuvo que el contrato vence en agosto. Juan Silva dijo que la boleta sigue impaga.",
            "Según María Pérez, el contrato vence en agosto.",
            "Según Juan Silva, el contrato vence en agosto.",
        ),
        # 2. Estilo indirecto y atribuciones nominales/escindidas
        (
            "indirecto_dijo_que",
            "La Fiscalía afirmó que existen facturas sin respaldo en la corporación. La Contraloría sostuvo que la auditoría sigue en curso.",
            "La Fiscalía señaló que hay facturas sin respaldo en la corporación.",
            "La Contraloría afirmó que existen facturas sin respaldo en la corporación.",
        ),
        (
            "indirecto_de_acuerdo_con",
            "El Banco Central proyectó que la inversión caerá 2 % este trimestre. El Ministerio de Hacienda estimó un repunte hacia diciembre.",
            "De acuerdo con el Banco Central, la inversión caerá 2 % este trimestre.",
            "De acuerdo con el Ministerio de Hacienda, la inversión caerá 2 % este trimestre.",
        ),
        (
            "indirecto_a_juicio_de",
            "La Defensoría Penal advirtió que las audiencias se retrasan por falta de defensores. El Poder Judicial indicó que reorganizará las salas.",
            "A juicio de la Defensoría Penal, las audiencias se retrasan por falta de defensores.",
            "A juicio del Poder Judicial, las audiencias se retrasan por falta de defensores.",
        ),
        (
            "indirecto_segun_intercambiado",
            "Según el sindicato, la empresa redujo los turnos nocturnos sin aviso.",
            "El sindicato sostuvo que la empresa redujo los turnos nocturnos sin aviso.",
            "Según la empresa, el sindicato redujo los turnos nocturnos sin aviso.",
        ),
        (
            "indirecto_cita_directa",
            "«El puente no soporta camiones de carga», advirtió el colegio de ingenieros. La concesionaria dijo que espera el peritaje.",
            "El colegio de ingenieros alertó que el puente no soporta camiones de carga.",
            "La concesionaria advirtió que el puente no soporta camiones de carga.",
        ),
        # 3. Siglas (con paréntesis, sin paréntesis, iniciales y silábicas chilenas)
        (
            "sigla_con_parentesis",
            "El Servicio de Impuestos Internos (SII) informó que la recaudación subió 4 %. El Instituto Nacional de Estadísticas (INE) reportó un desempleo de 8 %.",
            "Según el SII, la recaudación subió 4 %.",
            "Según el INE, la recaudación subió 4 %.",
        ),
        (
            "sigla_sin_parentesis",
            "El Instituto Nacional de Estadísticas estimó una inflación de 3,5 %. El Banco Central proyectó un crecimiento de 2,1 %.",
            "El INE estimó una inflación de 3,5 %.",
            "El BCCh estimó una inflación de 3,5 %.",
        ),
        (
            "sigla_silabica_ministerios",
            "El Ministerio de Salud alertó un alza de consultas respiratorias. El Ministerio de Educación suspendió las clases en tres comunas.",
            "El Minsal alertó un alza de consultas respiratorias.",
            "El Mineduc alertó un alza de consultas respiratorias.",
        ),
        (
            "sigla_silabica_servicios",
            "El Servicio Nacional del Consumidor ofició a la distribuidora por cobros duplicados. La Superintendencia del Medio Ambiente formuló cargos por ruidos.",
            "El Sernac ofició a la distribuidora por cobros duplicados.",
            "La SMA ofició a la distribuidora por cobros duplicados.",
        ),
        (
            "sigla_en_fuente_y_destino",
            "La CMF sancionó a la corredora por incumplir límites de liquidez. La FNE archivó la denuncia por colusión.",
            "La CMF multó a la corredora por incumplir límites de liquidez.",
            "La FNE sancionó a la corredora por incumplir límites de liquidez.",
        ),
        (
            "sigla_internacional",
            "La OMS recomendó reforzar la vacunación invernal. La OCDE proyectó un menor crecimiento salarial.",
            "Según la OMS, conviene reforzar la vacunación invernal.",
            "Según la OCDE, conviene reforzar la vacunación invernal.",
        ),
        # 4. Dos actores en la misma oración y bajo solapamiento léxico
        (
            "dos_actores_tercer_atribuidor",
            "La diputada Carla Medel acusó a la seremi de Vivienda de adelantar pagos a una fundación sin exigir garantías. La seremi lo niega y la Contraloría aún no se pronuncia.",
            "La seremi de Vivienda adelantó pagos a una fundación sin exigir garantías, según acusa la diputada Carla Medel. La repartición lo niega.",
            "La seremi de Vivienda adelantó pagos a una fundación sin exigir garantías, según determinó la Contraloría. La repartición lo niega.",
        ),
        (
            "dos_actores_apositiva_y_propia",
            "La minera Valle Dorado estimó en su presentación ante el comité técnico que la nueva planta de recirculación reducirá a la mitad el uso de agua fresca en sus procesos. La dirección regional de aguas aún revisa esos cálculos antes de emitir su pronunciamiento.",
            "La nueva planta de recirculación de la minera Valle Dorado reducirá a la mitad el consumo de agua fresca, según estimó la propia compañía.",
            "La nueva planta de recirculación de la minera Valle Dorado reducirá a la mitad el consumo de agua fresca, según estimó la dirección regional de aguas.",
        ),
        (
            "bajo_solapamiento_sin_cifra",
            "La fundación redactó el reglamento interno del refugio. La municipalidad financió el arriendo del inmueble.",
            "El reglamento interno lo escribió la fundación.",
            "El reglamento interno lo escribió la municipalidad.",
        ),
        (
            "bajo_solapamiento_cifra_unica",
            "El estudio de la universidad calcula 450 árboles enfermos en el parque. La empresa contratista propone podar 120 ejemplares.",
            "Los 450 árboles enfermos son un cálculo de la universidad.",
            "Los 450 árboles enfermos son un cálculo de la empresa contratista.",
        ),
    ],
)
def test_atribucion_actores_integracion(caso_id, pauta, correcto, incorrecto):
    rc, tc = _tipos_fidelidad(correcto, pauta)
    ri, ti = _tipos_fidelidad(incorrecto, pauta)
    assert not tc, f"{caso_id} produjo falsa alarma en correcto: {tc}"
    assert rc["estado_fidelidad"] == "sin_alertas", caso_id
    assert "posible_cambio_atribucion" in ti, f"{caso_id} no detectó atribución en incorrecto: {ti}"
    assert ri["estado_fidelidad"] == "pendiente" and ri["veredicto"] == "CORREGIR", caso_id
    assert any(a["tipo"] == "posible_cambio_atribucion" and a.get("fuente") for a in ri["alertas_fidelidad"]), caso_id


def test_sigla_en_fuente_expandida_en_destino():
    pauta = "La DGA advirtió que el caudal del río cayó 20 %. El MOP anunció la reparación de compuertas."
    correcto = "La dirección general de aguas advirtió que el caudal del río cayó 20 %."
    incorrecto = "El ministerio de obras públicas advirtió que el caudal del río cayó 20 %."
    _, tc = _tipos_fidelidad(correcto, pauta)
    _, ti = _tipos_fidelidad(incorrecto, pauta)
    assert "posible_cambio_atribucion" not in tc
    assert "posible_cambio_atribucion" in ti


def test_atribucion_en_capa_resumen_y_titulo():
    pauta = (
        "El Instituto Nacional de Estadísticas estimó que la flota activa cayó 12 % en el último año. "
        "Por su parte, la Contraloría detectó atrasos en la rendición de subsidios rurales."
    )
    cuerpo = (
        "El INE estimó que la flota activa cayó 12 % en el último año. "
        "La Contraloría detectó atrasos en la rendición de subsidios rurales."
    )
    r_ok = rv.revisar(
        cuerpo,
        genero="reportaje_datos",
        pauta=pauta,
        capas={
            "titulo": "El INE estimó una caída de 12 % en la flota activa",
            "resumen": "Según el INE, la flota activa cayó 12 % en el último año.",
        },
    )
    assert r_ok["estado_fidelidad"] == "sin_alertas"

    r_bad = rv.revisar(
        cuerpo,
        genero="reportaje_datos",
        pauta=pauta,
        capas={
            "resumen": "Según la Contraloría, la flota activa cayó 12 % en el último año.",
        },
    )
    assert r_bad["estado_fidelidad"] == "pendiente"
    assert any(a["capa"] == "resumen" and a["tipo"] == "posible_cambio_atribucion" for a in r_bad["alertas_fidelidad"])


@pytest.mark.parametrize(
    "archivo",
    [
        "contrastes_v7.jsonl",
        "transferencia_v7_neon4.jsonl",
        "transferencia_v7_opus56.jsonl",
    ],
)
def test_regresion_bancos_atribucion_v7(archivo):
    casos = [json.loads(l) for l in (BASE / archivo).read_text(encoding="utf-8").splitlines()]
    atrib = [c for c in casos if c["familia"] == "atribucion"]
    assert atrib
    for c in atrib:
        _, tc = _tipos_fidelidad(c["correcto"], c["pauta"])
        _, ti = _tipos_fidelidad(c["incorrecto"], c["pauta"])
        assert "posible_cambio_atribucion" not in tc, f"FA en {c['id']}: {tc}"
        assert "posible_cambio_atribucion" in ti, f"No detectado {c['id']}: {ti}"


def test_cero_falsas_alarmas_atribucion_en_piloto_v71():
    bench = {r["id"]: r for r in map(json.loads, (BASE / "bench_v71_12.jsonl").read_text(encoding="utf-8").splitlines())}
    evid = [json.loads(l) for l in (BASE / "piloto-v71/evidencia.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(evid) == 12
    falsas = []
    for row in evid:
        pauta = bench[row["id"]]["user"]
        for ver in ("v7", "v7.1"):
            t = row[ver]["texto"]
            capas = {k: t[k] for k in ("titulo", "bajada", "grafico", "resumen") if t.get(k)}
            r = rv.revisar(t["output"], genero="reportaje_datos", pauta=pauta, capas=capas)
            for a in r["alertas_fidelidad"]:
                if a["tipo"] == "posible_cambio_atribucion":
                    falsas.append((row["id"], ver, a["capa"], a["fragmento"]))
        r_aj = rv.revisar(
            row["v7.1"]["texto"]["output"],
            genero="reportaje_datos",
            pauta=pauta,
            capas={"resumen": row["ajuste"]["resumen"]},
        )
        for a in r_aj["alertas_fidelidad"]:
            if a["capa"] == "resumen" and a["tipo"] == "posible_cambio_atribucion":
                falsas.append((row["id"], "ajuste", "resumen", a["fragmento"]))
    assert falsas == []
