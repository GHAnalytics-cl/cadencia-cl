"""Alcance, polaridad, causa, ausencia y estado en la ruta pública de reportaje_datos.

Cada contradicción va con una paráfrasis fiel de la misma fuente. Los pares se
usaron para desarrollar las reglas y no miden rendimiento en textos nuevos.
"""
import json
from pathlib import Path

import pytest
from cadencia_cl.revisar_cli import _cargar_revisor

rv = _cargar_revisor()
BASE = Path(__file__).resolve().parents[1] / "datos/eval/skill"


def tipos(texto, pauta):
    r = rv.revisar(texto, genero="reportaje_datos", pauta=pauta)
    return {a["tipo"].removeprefix("posible_cambio_") for a in r["alertas_fidelidad"]}


def directo(fuente, texto, otras=()):
    return rv._v8_alcance(rv.plegar(fuente), rv.plegar(texto), [rv.plegar(o) for o in otras])


# tipo, fuente, paráfrasis fiel, contradicción
PARES = [
    ("alcance", "El 41% de los apoderados que contestaron el formulario pidió cambiar el horario de salida.",
     "Pidió cambiar el horario de salida el 41% de los apoderados que respondieron.",
     "El 41% de los apoderados pidió cambiar el horario de salida."),
    ("alcance", "En el 18% de los pozos de la muestra se midió arsénico sobre la norma.",
     "El arsénico superó la norma en el 18% de los pozos muestreados.",
     "El arsénico superó la norma en el 18% de los pozos de la provincia."),
    ("alcance", "El 55% de los puentes de madera de Aysén necesita reparaciones.",
     "Necesita reparaciones el 55% de los puentes de madera de Aysén.",
     "Necesita reparaciones el 55% de todos los puentes de Aysén."),
    ("alcance", "Todas las postas de la provincia, salvo la de Caleta Mansa, tienen generador.",
     "Las postas de la provincia tienen generador, excepto la de Caleta Mansa.",
     "Todas las postas de la provincia tienen generador."),
    ("alcance", "La mayoría de los feriantes aceptó el nuevo horario de descarga.",
     "Buena parte de los feriantes aceptó el nuevo horario de descarga.",
     "Todos los feriantes aceptaron el nuevo horario de descarga."),
    ("alcance", "Algunos paraderos del recorrido quedaron sin iluminación durante el invierno.",
     "Durante el invierno hubo paraderos del recorrido sin iluminación.",
     "Todos los paraderos del recorrido quedaron sin iluminación durante el invierno."),
    ("alcance", "El programa cubre al menos 40 viviendas del cerro.",
     "El programa cubre como mínimo 40 viviendas del cerro.",
     "El programa cubre a lo más 40 viviendas del cerro."),
    ("alcance", "La rebaja beneficia a las pescadoras que tienen licencia vigente.",
     "La rebaja es para las pescadoras con licencia vigente.",
     "La rebaja beneficia a todas las pescadoras."),
    ("alcance", "La ordenanza rige solo para los locales del centro histórico.",
     "La ordenanza rige únicamente para los locales del centro histórico.",
     "La ordenanza rige no solo para los locales del centro histórico."),
    ("alcance", "El sondeo no es representativo de la región, advirtió el instituto.",
     "El instituto advirtió que el sondeo no representa a la región.",
     "El sondeo del instituto refleja lo que piensan los habitantes de la región."),
    ("alcance", "Un tercio de los taxistas entrevistados en Osorno usa la aplicación.",
     "Usa la aplicación un tercio de los taxistas de Osorno que fueron entrevistados.",
     "Usa la aplicación un tercio de los taxistas de Osorno."),
    ("alcance", "Ninguna sede, excepto la de Lota, funcionó el feriado.",
     "Solo la sede de Lota funcionó el feriado.",
     "Ninguna sede funcionó el feriado."),
    ("alcance", "Varias escuelas del valle suspendieron la jornada de la tarde.",
     "En el valle hubo escuelas que suspendieron la jornada de la tarde.",
     "Todas las escuelas del valle suspendieron la jornada de la tarde."),
    ("alcance", "La lancha puede llevar hasta 25 pasajeros por viaje.",
     "En cada viaje la lancha puede llevar un máximo de 25 pasajeros.",
     "La lancha lleva más de 25 pasajeros por viaje."),
    ("alcance", "El descuento corre para los arrendatarios que pagaron antes del 5 de mayo.",
     "Tienen descuento los arrendatarios que pagaron antes del 5 de mayo.",
     "El descuento corre para todos los arrendatarios."),
    ("alcance", "Entre los 90 jardines consultados respondieron 52, y la mitad de los que respondieron tiene cupos.",
     "De los jardines que respondieron, la mitad tiene cupos.",
     "La mitad de los jardines consultados tiene cupos."),
    ("negacion", "El peritaje no halló fisuras en la losa del segundo piso.",
     "En la losa del segundo piso, el peritaje no detectó fisuras.",
     "El peritaje detectó fisuras en la losa del segundo piso, sin precisar su origen."),
    ("negacion", "El reglamento permite ingresar bicicletas al parque durante la semana.",
     "Durante la semana se pueden ingresar bicicletas al parque.",
     "El reglamento prohíbe ingresar bicicletas al parque durante la semana."),
    ("negacion", "La constructora incumplió los plazos fijados en el contrato.",
     "La constructora no cumplió los plazos fijados en el contrato.",
     "La constructora cumplió los plazos fijados en el contrato."),
    ("negacion", "Responder el cuestionario era voluntario para los funcionarios.",
     "Los funcionarios no estaban obligados a responder el cuestionario.",
     "Responder el cuestionario era obligatorio para los funcionarios."),
    ("negacion", "El municipio entregó las actas de marzo sin las firmas de los concejales.",
     "Las actas de marzo que entregó el municipio venían sin las firmas de los concejales.",
     "El municipio entregó las actas de marzo con las firmas de los concejales."),
    ("negacion", "El tribunal rechazó la demanda de los regantes.",
     "El tribunal no acogió la demanda de los regantes.",
     "El tribunal acogió la demanda de los regantes."),
    ("negacion", "La norma no exige inscripción previa y la oficina atiende sin reserva.",
     "La oficina atiende sin reserva y la norma no exige inscripción previa.",
     "La norma exige inscripción previa y la oficina atiende sin reserva."),
    ("negacion", "La sentencia no autoriza el cobro de intereses.",
     "La sentencia impide cobrar intereses.",
     "La sentencia autoriza el cobro de intereses, sin límite de plazo."),
    ("negacion", "El convenio excluye las prestaciones dentales.",
     "El convenio no cubre las prestaciones dentales.",
     "El convenio incluye las prestaciones dentales."),
    ("negacion", "El contrato fue declarado inválido por la Contraloría.",
     "La Contraloría declaró que el contrato no era válido.",
     "El contrato fue declarado válido por la Contraloría."),
    ("negacion", "El servicio no cobrará multas a quienes atrasen la devolución.",
     "Quienes atrasen la devolución quedarán libres de multas.",
     "El servicio cobrará multas a quienes atrasen la devolución, sin aviso previo."),
    ("negacion", "Nadie retiró las cajas de la bodega durante la huelga.",
     "Durante la huelga no se retiraron las cajas de la bodega.",
     "Un camión retiró las cajas de la bodega durante la huelga."),
    ("negacion", "La entrega de los subsidios se hizo sin visita previa.",
     "Los subsidios se entregaron sin una visita previa.",
     "La entrega de los subsidios se hizo con visita previa."),
    ("causa", "La caída de las ventas coincidió con el cierre de la avenida.",
     "Las ventas cayeron al mismo tiempo que se cerró la avenida.",
     "El cierre de la avenida provocó la caída de las ventas."),
    ("causa", "La matrícula subió después de la apertura del internado.",
     "Tras la apertura del internado subió la matrícula.",
     "La matrícula subió gracias a la apertura del internado."),
    ("causa", "El estudio no permite atribuir la baja de accidentes al nuevo semáforo.",
     "No se puede atribuir la baja de accidentes al nuevo semáforo, según el estudio.",
     "La baja de accidentes se debe al nuevo semáforo, según el estudio."),
    ("causa", "La sequía provocó el cierre de los pozos.",
     "El cierre de los pozos se debió a la sequía.",
     "El cierre de los pozos provocó la sequía."),
    ("causa", "El ruido fue uno de los factores del traslado de la escuela.",
     "El ruido influyó en el traslado de la escuela.",
     "El ruido fue la única causa del traslado de la escuela."),
    ("causa", "La mortandad de peces no se debe a la descarga de la planta.",
     "La descarga de la planta no explica la mortandad de peces.",
     "La mortandad de peces se debe al calor y a la descarga de la planta."),
    ("causa", "El aumento de consultas se asocia con los días de peor calidad del aire.",
     "Hubo más consultas en los días de peor calidad del aire.",
     "La mala calidad del aire causó el aumento de consultas."),
    ("causa", "El informe no demuestra que el fertilizante haya contaminado el estero.",
     "Falta probar que el fertilizante contaminó el estero, según el informe.",
     "La contaminación del estero fue provocada por el fertilizante, según el informe."),
    ("causa", "El retraso de las obras generó el alza de los costos.",
     "El alza de los costos fue consecuencia del retraso de las obras.",
     "El alza de los costos generó el retraso de las obras."),
    ("causa", "La iluminación contribuyó a la baja de robos en la plaza.",
     "La iluminación ayudó a que bajaran los robos en la plaza.",
     "La baja de robos en la plaza se debe exclusivamente a la iluminación."),
    ("causa", "Los reclamos aumentaron en paralelo con el cambio de proveedor.",
     "Los reclamos aumentaron mientras se cambiaba de proveedor.",
     "El cambio de proveedor hizo que los reclamos aumentaran."),
    ("ausencia", "No hay registro de accidentes en el paso nivel antes de 2019.",
     "Antes de 2019 no consta ningún accidente en el paso nivel.",
     "Antes de 2019 no hubo accidentes en el paso nivel."),
    ("ausencia", "Se desconoce si la empresa retiró los estanques.",
     "No hay información sobre el retiro de los estanques.",
     "La empresa retiró los estanques."),
    ("ausencia", "El informe no permite determinar si la carta llegó a la directora.",
     "Con el informe no se puede saber si la carta llegó a la directora.",
     "La carta llegó a la directora, de acuerdo con el informe."),
    ("ausencia", "La auditoría no encontró evidencia de sobornos en la licitación.",
     "No hay evidencia de sobornos en la licitación, según la auditoría.",
     "La auditoría descartó sobornos en la licitación."),
    ("ausencia", "El hospital no midió el ruido en las salas de noche.",
     "Falta información sobre el ruido nocturno en las salas del hospital.",
     "De noche no hubo ruido en las salas del hospital."),
    ("ausencia", "No consta que el inspector haya visitado la faena.",
     "En los registros no aparece una visita del inspector a la faena.",
     "El inspector nunca visitó la faena."),
    ("ausencia", "No se sabe si el gerente firmó la autorización.",
     "Se ignora si la autorización tiene la firma del gerente.",
     "El gerente firmó la autorización."),
    ("ausencia", "El catastro no tiene datos de las viviendas sin agua en Tirúa.",
     "Faltan datos sobre las viviendas sin agua en Tirúa.",
     "No hay viviendas sin agua en Tirúa, según el catastro."),
    ("ausencia", "No fue posible verificar si los fondos se devolvieron.",
     "No se pudo comprobar la devolución de los fondos.",
     "Los fondos se devolvieron."),
    ("estado", "La fiscalía investiga a tres notarios por el uso de poderes falsos.",
     "Tres notarios son investigados por la fiscalía por el uso de poderes falsos.",
     "Tres notarios fueron condenados por el uso de poderes falsos."),
    ("estado", "El concejo evalúa trasladar la feria al estacionamiento del estadio.",
     "El traslado de la feria al estacionamiento del estadio está en evaluación.",
     "El concejo decidió trasladar la feria al estacionamiento del estadio."),
    ("estado", "La gobernadora propuso ampliar el horario de las barcazas.",
     "La gobernadora planteó un horario más amplio para las barcazas.",
     "La gobernadora amplió el horario de las barcazas."),
    ("estado", "La cooperativa busca duplicar la producción de papas en dos años.",
     "Duplicar la producción de papas en dos años es la meta de la cooperativa.",
     "La cooperativa duplicó la producción de papas en dos años."),
    ("estado", "Las faenas del consultorio comenzaron en mayo y tienen un avance de 60%.",
     "El consultorio lleva un avance de 60% desde que comenzaron las faenas en mayo.",
     "El consultorio fue inaugurado tras las faenas que comenzaron en mayo."),
    ("estado", "La licitación del alcantarillado recibió ofertas de dos empresas.",
     "Dos empresas presentaron ofertas en la licitación del alcantarillado.",
     "La licitación del alcantarillado fue adjudicada a dos empresas."),
    ("estado", "La Comisión de Hacienda del Senado aprobó la rebaja de contribuciones.",
     "La rebaja de contribuciones fue aprobada en la Comisión de Hacienda del Senado.",
     "El Senado aprobó la rebaja de contribuciones."),
    ("estado", "El muro podría ceder con las lluvias de julio.",
     "Existe riesgo de que el muro ceda con las lluvias de julio.",
     "El muro cedió con las lluvias de julio."),
    ("estado", "La Superintendencia abrió un sumario a la clínica por cobros duplicados.",
     "La clínica enfrenta un sumario de la Superintendencia por cobros duplicados.",
     "La Superintendencia multó a la clínica por cobros duplicados."),
    ("estado", "El reglamento de ferias sigue en consulta pública.",
     "Continúa la consulta pública sobre el reglamento de ferias.",
     "El reglamento de ferias entró en vigencia tras la consulta pública."),
    ("estado", "El rector recomendó suspender las clases del viernes.",
     "La recomendación del rector es suspender las clases del viernes.",
     "El rector suspendió las clases del viernes."),
    ("estado", "El gobierno regional anunció que busca comprar tres barcazas.",
     "La compra de tres barcazas es un anuncio del gobierno regional.",
     "El gobierno regional compró tres barcazas."),
    ("estado", "La pasarela está en construcción desde agosto.",
     "Desde agosto se construye la pasarela.",
     "La pasarela entró en servicio en agosto."),
    ("estado", "El municipio adjudicó el retiro de escombros a una empresa de Angol.",
     "Una empresa de Angol se adjudicó el retiro de escombros.",
     "El municipio firmó el contrato por el retiro de escombros con una empresa de Angol."),
    ("estado", "El consejo discute si cerrar la caleta en invierno.",
     "El cierre de la caleta en invierno está en discusión en el consejo.",
     "El consejo resolvió cerrar la caleta en invierno."),
]


@pytest.mark.parametrize("tipo,fuente,fiel,contradice", PARES, ids=[f"{p[0]}-{i}" for i, p in enumerate(PARES)])
def test_pares_minimos(tipo, fuente, fiel, contradice):
    assert directo(fuente, contradice) == tipo
    assert directo(fuente, fiel) is None
    assert tipos(contradice, fuente)


@pytest.mark.parametrize("fuente,fiel", [(p[1], p[2]) for p in PARES])
def test_parafrasis_fiel_sin_alertas_publicas(fuente, fiel):
    assert not tipos(fiel, fuente)


# Redacción fiel con las mismas marcas: complemento, condición, contraste y orden.
@pytest.mark.parametrize("fuente,fiel", [
    ("De 36 cocinerías, 29 cumplieron la norma de extracción.", "Siete cocinerías incumplieron la norma de extracción."),
    ("El liceo no entregó las actas de marzo.", "El liceo entregó las actas de abril."),
    ("Los menores pueden entrar a la piscina solo si los acompaña un adulto.",
     "Los menores no pueden entrar a la piscina sin un adulto."),
    ("De los 80 cortos, 12 figuran sin crédito de sonido.", "Los otros 68 cortos figuran con crédito de sonido."),
    ("La empresa no detectó filtraciones en el estanque norte, pero sí en el estanque sur.",
     "La empresa detectó filtraciones en el estanque sur."),
    ("El museo cobra entrada, aunque es gratuito los domingos.", "Los domingos no se cobra entrada en el museo."),
    ("El centro de salud atendió a todas las pacientes inscritas, salvo a dos que se mudaron.",
     "El centro de salud atendió a todas las pacientes inscritas que siguen en la comuna."),
    ("Treinta organizaciones completaron la ficha y 23 pidieron conservar el permiso.",
     "23 de las 30 organizaciones pidieron conservar el permiso."),
    ("El aumento de la tarifa se debe al alza del combustible, no a los sueldos.",
     "La tarifa aumentó por el alza del combustible."),
    ("El director no descartó cerrar el gimnasio.", "El director contempla la posibilidad de cerrar el gimnasio."),
    ("La alcaldesa se comprometió a encargar un estudio de suelos.", "La alcaldesa encargó un estudio de suelos."),
    ("La comisión evaluó cerrar la escuela y finalmente la cerró.", "La comisión cerró la escuela tras evaluar la medida."),
    ("El hospital no respondió las preguntas sobre la lista de espera.", "La lista de espera del hospital sigue sin respuesta."),
    ("El comité no aprobó el presupuesto por falta de quórum.", "El presupuesto quedó sin aprobar porque faltó quórum en el comité."),
])
def test_marcas_iguales_sin_contradiccion(fuente, fiel):
    assert directo(fuente, fiel) is None


@pytest.mark.parametrize("tipo,fuente,otra,texto", [
    ("estado", "La fiscalía investigó al gerente por el uso de poderes falsos.",
     "El gerente fue condenado en diciembre.", "El gerente fue condenado por el uso de poderes falsos."),
    ("estado", "El concejo evaluó trasladar la feria.", "La feria se trasladó en agosto.", "El concejo trasladó la feria."),
    ("causa", "La caída de las ventas coincidió con el cierre de la avenida.",
     "Según el peritaje, el cierre de la avenida provocó la caída de las ventas.",
     "El cierre de la avenida provocó la caída de las ventas."),
])
def test_otra_oracion_documenta_el_hecho(tipo, fuente, otra, texto):
    assert directo(fuente, texto) == tipo
    assert directo(fuente, texto, [otra]) is None


def test_etapa_negada_en_otra_oracion_no_respalda():
    fuente = "El municipio adjudicó la reparación del gimnasio a una constructora local."
    otra = "El contrato no se ha firmado, porque falta la boleta de garantía."
    texto = "El municipio firmó el contrato con la constructora local para reparar el gimnasio."
    assert directo(fuente, texto, [otra]) == "estado"


def test_transferencia_v7_como_desarrollo():
    casos = [json.loads(linea) for origen in ("opus56", "neon4")
             for linea in (BASE / f"transferencia_v7_{origen}.jsonl").read_text(encoding="utf-8").splitlines()]
    casos = [c for c in casos if c["familia"] in ("universo", "negacion", "estado")]
    assert len(casos) == 18
    for c in casos:
        assert not tipos(c["correcto"], c["pauta"]), c["id"]
        assert tipos(c["incorrecto"], c["pauta"]), c["id"]


def test_piloto_v71_fiel_no_agrega_alertas():
    pautas = {c["id"]: c["user"] for c in map(json.loads, (BASE / "bench_v71_12.jsonl").read_text(encoding="utf-8").splitlines())}
    comparadas = 0
    for caso in map(json.loads, (BASE / "piloto-v71/evidencia.jsonl").read_text(encoding="utf-8").splitlines()):
        fuentes = [rv.plegar(o) for o in rv.dividir_oraciones(pautas[caso["id"]])]
        textos = [caso["ajuste"]["resumen"], *caso["v7"]["texto"].values(), *caso["v7.1"]["texto"].values()]
        for frase in (rv.plegar(o) for t in textos for o in rv.dividir_oraciones(t)):
            for fuente in fuentes:
                # Más exigente que la alineación real: toda fuente que comparta dos anclas.
                if len(rv._anclas_datos(fuente) & rv._anclas_datos(frase)) >= 2:
                    comparadas += 1
                    assert rv._v8_alcance(fuente, frase) is None, (caso["id"], fuente, frase)
    assert comparadas > 1000
