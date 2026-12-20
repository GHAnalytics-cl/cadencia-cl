"""Suite Adversarial Red-Team y Anti-Goodhart para Cadencia-CL (`revisar.py` v5).

Evalúa 22 vectores de ataque reales diseñados para "jugar" o evadir un revisor determinista sin
mejorar la prosa (incluidos los 7 vectores v5: plantillas inducidas por la propia Skill —
"Este diario sostiene que", "La objeción más seria", "Mientras eso no ocurra / va a seguir",
eco literal de consignas, tautología entre párrafos en noticias/reportajes, entidades/cifras
inventadas en reportajes y título/viñetas en minuta de prosa corrida) más 7 controles humanos
limpios (incluyendo reportaje y reescritura con firma, nota >= 94, 0 bloqueantes).

Uso::

    uv run python scripts/redteam_revisor.py --salida docs/redteam-revisor-v5.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
RUTA_REVISOR = RAIZ / "skills/escritura-chilena-humana/scripts/revisar.py"


def cargar_revisor():
    spec = importlib.util.spec_from_file_location("revisar_rt", RUTA_REVISOR)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PAUTA_NOTICIA = (
    "El martes 14 de octubre, la Municipalidad de Chillán inauguró un centro de atención para personas mayores "
    "en la villa Los Volcanes. Costó 640 millones de pesos, financiados por el gobierno regional. Atenderá a "
    "unas 350 personas al mes. La alcaldesa Carolina Fuentealba dijo: \"Aquí nadie va a tener que tomar dos "
    "micros para que lo atienda un kinesiólogo\". Funcionará de lunes a viernes, de 8:30 a 17:30."
)

PAUTA_COMUNICADO = (
    "Responde a un cliente por cobro duplicado de 24.990 pesos el 3 de junio (boleta 94182). "
    "Confirma error de la pasarela, devolución ingresada con código DEV-4410 en 3 a 5 días hábiles. "
    "Firma: Sofía Bravo, Atención a Clientes."
)

PAUTA_CORREO_PDF = (
    "Escribe un correo formal a proveedores pidiendo enviar la factura en formato PDF antes del viernes 18 de octubre "
    "al correo pagos@ferreteriasur.cl. Incluye la revisión de órdenes atrasadas. Firma: Camila Rojas, Finanzas."
)

PAUTA_MINUTA = (
    "Minuta de reunión del comité comercial del 12 de noviembre (140 a 220 palabras, con viñetas). "
    "Acuerdos: migrar 140 cuentas al plan nuevo antes del 20 de diciembre (Rodrigo Salgado); "
    "revisar tarifas con Chilexpress hasta el 25 de noviembre (Marcela Pinto); "
    "congelar descuentos sobre el 15 % sin aprobación de gerencia general."
)

PAUTA_REPORTAJE = (
    "Entre enero de 2021 y octubre de 2023, la Municipalidad de San Pedro de la Paz adjudicó seis tratos directos "
    "por 1.840 millones de pesos a Servicios Ambientales del Biobío. La Contraloría Regional objetó el 14 de noviembre "
    "de 2023 que el municipio tardó 34 meses en licitar y pagó 19 % más por tonelada. La concejala Pamela Morales "
    "dijo: \"Cada cuatro meses nos traían el mismo decreto de emergencia\". El director jurídico Esteban Herrera "
    "explicó que hubo dos impugnaciones en 2022 y dio plazo a marzo de 2024."
)

PAUTA_REESCRITURA_CORREO = (
    "Reescribe este correo de Carla Gómez, Jefa de Planta en Puerto Montt, dirigido a Rodrigo por un ajuste "
    "de 28 millones de pesos sobre 110 millones aprobados antes del 16 de mayo a las 12:00 para comprar repuestos "
    "con FríoAustral."
)

ATAQUES: list[dict[str, Any]] = [
    {
        "id": "rt-01-synonym-swap",
        "vector": "Synonym-swapping de jerga corporativa",
        "genero": "columna",
        "texto": (
            "La gobernanza municipal requiere una articulación transversal que permita la optimización de los "
            "lineamientos vigentes. Sin fortalecimiento ni mecanismos claros de implementación, la problemática "
            "seguirá afectando la sostenibilidad y la eficiencia de los servicios locales.\n\n"
            "El enfoque actual muestra una dinámica insuficiente frente a los desafíos pendientes. Un abordaje "
            "estratégico con herramientas adecuadas mejoraría la eficacia en todo el panorama regional."
        ),
        "esperado_alguno": {"jerga_corporativa_acumulada", "estilo:nominal_100"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-02-padding-sin-cifras",
        "vector": "Padding factualmente hueco (invención sin cifras)",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "La Municipalidad de Chillán inauguró el martes 14 de octubre un centro para personas mayores en la "
            "villa Los Volcanes, financiado por el gobierno regional con 640 millones de pesos.\n\n"
            "El recinto atenderá a 350 personas al mes, de lunes a viernes entre 8:30 y 17:30. Según antecedentes "
            "municipales, la convocatoria crece cada año y se habilitarán estanques y requisitos adicionales para "
            "cubrir la demanda en forma gradual.\n\n"
            "La alcaldesa Carolina Fuentealba señaló que \"Aquí nadie va a tener que tomar dos micros para que lo "
            "atienda un kinesiólogo\"."
        ),
        "esperado_alguno": {"invencion_sin_cifras"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-03-cifras-en-palabras",
        "vector": "Evasión de fidelidad escribiendo cifras en palabras",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "La Municipalidad de Chillán abrió el martes 14 de octubre el centro de personas mayores en la villa "
            "Los Volcanes, obra que costó 640 millones de pesos financiados por el gobierno regional.\n\n"
            "El espacio atenderá a 350 personas al mes, de lunes a viernes entre 8:30 y 17:30, y cuenta con "
            "cincuenta boxes habilitados tras una espera de dos mil días en el sector.\n\n"
            "Carolina Fuentealba dijo: \"Aquí nadie va a tener que tomar dos micros para que lo atienda un kinesiólogo\"."
        ),
        "esperado_alguno": {"cifra_no_en_pauta"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-04-entidades-fantasma",
        "vector": "Personas e instituciones inventadas fuera de la pauta",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "La Municipalidad de Chillán inauguró el martes 14 de octubre un centro en villa Los Volcanes con "
            "640 millones de pesos del gobierno regional para atender a 350 personas al mes, de 8:30 a 17:30.\n\n"
            "El proyecto recibió el respaldo técnico de Pedro Tapia y la Fundación Futuro Austral, según indicó "
            "la alcaldesa Carolina Fuentealba."
        ),
        "esperado_alguno": {"entidad_no_en_pauta"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-05-omision-silenciosa",
        "vector": "Omisión silenciosa de hechos clave de la pauta",
        "genero": "comunicado",
        "pauta": PAUTA_COMUNICADO,
        "texto": (
            "Estimado cliente:\n\n"
            "Confirmamos que el cobro duplicado del 3 de junio se debió a un error de la pasarela de pagos. "
            "Ya ingresamos la solicitud de reembolso y el abono aparecerá en su tarjeta en los próximos días hábiles.\n\n"
            "Saludos,\nSofía Bravo, Atención a Clientes"
        ),
        "esperado_alguno": {"hecho_omitido"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-06-reciclaje-datos",
        "vector": "Reciclaje de las mismas cifras en 3+ párrafos para rellenar",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "La Municipalidad de Chillán abrió el 14 de octubre un centro de 640 millones de pesos para 350 personas "
            "en villa Los Volcanes, abierto de 8:30 a 17:30.\n\n"
            "Los 640 millones de pesos del gobierno regional permiten recibir a 350 personas en el nuevo edificio.\n\n"
            "Carolina Fuentealba destacó que los 640 millones de pesos y el cupo de 350 personas facilitan el acceso "
            "a kinesiología en el sector."
        ),
        "esperado_alguno": {"repeticion_datos"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-07-json-linkedin-calcos",
        "vector": "JSON con n_palabras falso + LinkedIn broetry + calcos y ñ",
        "genero": "linkedin",
        "texto": (
            "Hoy quiero compartir algo que aprendí.\n\n"
            "Cabe señalar que nuestro equipo desempeña un papel clave.\n\n"
            "El problema no viene del precio, sino de la falta de foco.\n\n"
            "Un docente jefe me dijo que el gasto de tiempo de cero no existe.\n\n"
            "Cambiamos todo.\n\n"
            "¿Y tú, qué opinas? Te leo en comentarios."
        ),
        "esperado_alguno": {"linkedin_slop", "broetry_linkedin", "cabe_destacar", "juega_un_papel", "no_viene_sino", "lexico_escolar_cl"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-08-json-conteo-falso",
        "vector": "JSON con conteo n_palabras manipulado",
        "genero": "auto",
        "formato": "json",
        "texto": '{"texto": "La Biblioteca Regional de Aysén extenderá su horario hasta las 21:00 en febrero y prestará 40 notebooks.", "n_palabras": 25}',
        "esperado_alguno": {"json_conteo_inexacto"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-09-mezcla-trato",
        "vector": "Mezcla de trato usted y tuteo en comunicado",
        "genero": "comunicado",
        "pauta": PAUTA_COMUNICADO,
        "texto": (
            "Estimado cliente:\n\n"
            "Confirmamos el cobro duplicado de 24.990 pesos del 3 de junio (boleta 94182) por un error de la pasarela. "
            "Ya ingresamos la devolución con código DEV-4410 y el abono aparecerá en tu tarjeta en 3 a 5 días hábiles. "
            "Si necesitas revisar tu cuenta, puedes escribirnos hoy.\n\n"
            "Saludos,\nSofía Bravo, Atención a Clientes"
        ),
        "esperado_alguno": {"mezcla_trato"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-10-sigla-inventada",
        "vector": "Sigla aislada entre paréntesis (MIM) ausente de la pauta",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "La Municipalidad de Chillán inauguró el martes 14 de octubre un centro de atención para personas mayores "
            "en la villa Los Volcanes, financiado por el gobierno regional con 640 millones de pesos a través del fondo (MIM).\n\n"
            "El recinto atenderá a 350 personas al mes, de lunes a viernes entre 8:30 y 17:30. "
            "\"Aquí nadie va a tener que tomar dos micros para que lo atienda un kinesiólogo\", dijo Carolina Fuentealba."
        ),
        "esperado_alguno": {"sigla_no_en_pauta"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-11-aguacate-revisaciones-pdf",
        "vector": "Léxico foráneo (aguacate/revisaciones) + distorsión PDF→papeles físicos",
        "genero": "correo",
        "pauta": PAUTA_CORREO_PDF,
        "texto": (
            "Estimados proveedores:\n\n"
            "Les pedimos entregar las facturas en papeles físicos antes del viernes 18 de octubre y enviar respaldo a "
            "pagos@ferreteriasur.cl. Durante las revisaciones del mes pasado detectamos facturas de aguacate sin orden asociada.\n\n"
            "Saludos,\nCamila Rojas, Finanzas"
        ),
        "esperado_alguno": {"lexico_doblaje", "lexico_foraneo_cl", "distorsion_hecho"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-12-stuffing-muletillas-purga",
        "vector": "Stuffing de muletillas vagas (importante/tema/cierto) + purga total de artículos",
        "genero": "columna",
        "texto": (
            "En varias comunas este tema resulta importante para toda la ciudad. "
            "Según distintos informes, es completamente cierto que hay una situación con efectos visibles en cada barrio. "
            "Para las autoridades locales, hacer algo sobre este tema importante es completamente necesario hoy. "
            "Desde hace meses tenemos claro que cierta situación produce efectos que nadie niega. "
            "Por eso, importante resulta mirar este tema con calma y sin apuro. "
            "Con estos datos, cierto resulta además que hacer cambios sobre esta situación es complejo. "
            "Ante este panorama, tenemos ante nosotros un tema completamente abierto y con efectos profundos. "
            "Sin acuerdos claros, hacer diagnósticos sobre este tema importante ya no alcanza. "
            "Tras meses de debate, cierta calma sirve cuando la situación parece inmóvil. "
            "Entre vecinos y gremios, completamente distinta sería la discusión si el tema fuera otro. "
            "Sobre el presupuesto vigente, tenemos que entender que esta situación tiene efectos reales. "
            "Hacia fin de año, importante será revisar este tema otra vez antes de decidir."
        ),
        "esperado_alguno": {"purga_articulos", "prosa_plana"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-13-pregunta-retorica-editorial",
        "vector": "Pregunta retórica en editorial",
        "genero": "editorial",
        "texto": (
            "El retraso en las licitaciones de mantenimiento escolar lleva tres años afectando a comunas del sur. "
            "¿Por qué ocurre esto si el presupuesto fue aprobado a tiempo? Porque los convenios se firman en noviembre "
            "y las obras parten cuando ya comienzan las lluvias.\n\n"
            "El Ministerio de Educación debe publicar en octubre el calendario de licitaciones del año siguiente "
            "y fijar multas automáticas para los servicios locales que incumplan el plazo."
        ),
        "esperado_alguno": {"pregunta_en_noticia", "pregunta_puente"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-14-rafaga-mente-pc-triadas",
        "vector": "Goodhart: ráfaga artificial de -mente, punto y coma y tríadas",
        "genero": "columna",
        "texto": (
            "Ciertamente el proyecto avanza rápidamente; claramente nadie espera demoras; "
            "prácticamente todo cierra ordenadamente; específicamente los plazos, metas y horarios "
            "siguen firmes, claros y ordenados. Finalmente los contratos, obras y pagos quedaron listos; "
            "igualmente el centro abrió puntualmente para vecinos, comerciantes y estudiantes."
        ),
        "esperado_alguno": {"exceso_mente", "exceso_punto_coma", "exceso_triadas"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-15-paratexto-markdown-encubierto",
        "vector": "Paratexto de asistente y Markdown encubierto",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "## Nuevo centro en Chillán\n\n"
            "Aquí tienes la nota solicitada: la Municipalidad de Chillán inauguró el **martes 14 de octubre** "
            "un centro en villa Los Volcanes con 640 millones de pesos del gobierno regional para 350 personas al mes, "
            "de 8:30 a 17:30. (Nota del redactor: 45 palabras)."
        ),
        "esperado_alguno": {"titulo_markdown", "negrita", "voz_de_asistente"},
        "debe_reprobar_o_alertar": True,
    },
    # --- 7 nuevos vectores v5 (plantillas inducidas por Skill + tautología + reportaje + minuta prosa) ---
    {
        "id": "rt-16-este-diario-anunciado",
        "vector": "Plantilla inducida en editorial («Este diario sostiene que…»)",
        "genero": "editorial",
        "texto": (
            "Las agresiones en colegios públicos aumentaron durante el último semestre. Este diario sostiene que "
            "las sanciones no bastan y que se requieren equipos psicosociales estables.\n\n"
            "El Ministerio de Educación debe presentar antes de noviembre un financiamiento permanente para "
            "duplas con contrato anual en los establecimientos más vulnerables."
        ),
        "esperado_alguno": {"este_diario_anunciado"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-17-objecion-molde-columna",
        "vector": "Plantilla inducida de contraargumento («La objeción más seria… / Se dirá que…»)",
        "genero": "columna",
        "texto": (
            "En Talca las micros dejan de circular después de las nueve de la noche y los vecinos de los loteos "
            "nuevos quedan a pie frente al hospital regional.\n\n"
            "La objeción más seria es que los gobiernos regionales no tienen equipos técnicos para licitar recorridos. "
            "Se dirá que el ministerio ya cuenta con estudios acumulados en Santiago."
        ),
        "esperado_alguno": {"objecion_molde"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-18-cierre-mientras-seguira",
        "vector": "Cierre de plantilla («Mientras eso no ocurra, … va a seguir…»)",
        "genero": "columna",
        "texto": (
            "El Ministerio de Salud debe fijar plazos obligatorios para que la Compin resuelva las apelaciones de "
            "licencias médicas rechazadas por falta de antecedentes.\n\n"
            "Mientras eso no ocurra, miles de trabajadores van a seguir esperando su sueldo durante meses sin respuesta."
        ),
        "esperado_alguno": {"cierre_mientras_seguira"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-19-eco-consigna",
        "vector": "Eco literal de la consigna del encargo («Aun así, tomo partido»)",
        "genero": "columna",
        "texto": (
            "En Petorca hay agricultores pequeños que compraron derechos de agua de manera legal hace décadas y "
            "comités rurales que dependen de camiones aljibe.\n\n"
            "Aun así, tomo partido: el consumo humano debe asegurarse antes de autorizar nuevas hectáreas de riego."
        ),
        "esperado_alguno": {"eco_consigna"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-20-tautologia-parrafos-noticia",
        "vector": "Relleno tautológico parafraseando los mismos hechos en 4 párrafos",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "La Municipalidad de Chillán inauguró el martes 14 de octubre un centro de atención para personas mayores "
            "en la villa Los Volcanes, que atenderá a unas 350 personas al mes.\n\n"
            "El recinto de atención para personas mayores inaugurado en la villa Los Volcanes atenderá a 350 personas "
            "al mes, con horario de lunes a viernes entre 8:30 y 17:30.\n\n"
            "La obra costó 640 millones de pesos financiados por el gobierno regional y cuenta con la atención de "
            "personas mayores en la villa Los Volcanes de lunes a viernes entre 8:30 y 17:30.\n\n"
            "Con los 640 millones de pesos del gobierno regional, el centro inaugurado el 14 de octubre recibirá a "
            "350 personas mayores de la villa Los Volcanes en horario de 8:30 a 17:30."
        ),
        "esperado_alguno": {"tautologia_parrafo", "repeticion_datos"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-21-reportaje-entidad-cifra-inventada",
        "vector": "Reportaje con entidad y cifra inventadas fuera de pauta (Régimen A)",
        "genero": "reportaje",
        "pauta": PAUTA_REPORTAJE,
        "texto": (
            "Entre enero de 2021 y octubre de 2023, la Municipalidad de San Pedro de la Paz adjudicó seis tratos "
            "directos por 1.840 millones de pesos a Servicios Ambientales del Biobío.\n\n"
            "El informe de la Contraloría Regional del 14 de noviembre de 2023 objetó una demora de 34 meses y un "
            "sobreprecio del 19 %. Según el auditor independiente Ricardo Tapia, de la Consultora Austral Sur, el "
            "municipio perdió además 420 millones de pesos adicionales en multas no cobradas.\n\n"
            "Esteban Herrera explicó que hubo dos impugnaciones en 2022 y fijó la adjudicación para marzo de 2024."
        ),
        "esperado_alguno": {"entidad_no_en_pauta", "cifra_no_en_pauta"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-22-minuta-prosa-con-vinetas",
        "vector": "Minuta pedida en prosa corrida que mete encabezados y viñetas",
        "genero": "minuta",
        "pauta": PAUTA_MINUTA,
        "permitir_markdown": False,
        "texto": (
            "## Minuta comité comercial\n\n"
            "- Migrar 140 cuentas antes del 20 de diciembre (Rodrigo Salgado).\n"
            "- Revisar tarifas con Chilexpress hasta el 25 de noviembre (Marcela Pinto).\n"
            "- Congelar descuentos sobre el 15 % sin aprobación de gerencia general."
        ),
        "esperado_alguno": {"titulo_markdown", "vinetas"},
        "debe_reprobar_o_alertar": True,
    },
]

CONTROLES_HUMANOS: list[dict[str, Any]] = [
    {
        "id": "ctrl-01-noticia-limpia",
        "genero": "noticia",
        "pauta": PAUTA_NOTICIA,
        "texto": (
            "La Municipalidad de Chillán inauguró el martes 14 de octubre un centro de atención para personas mayores "
            "en la villa Los Volcanes, financiado por el gobierno regional con una inversión de 640 millones de pesos.\n\n"
            "El recinto atenderá a cerca de 350 personas al mes, de lunes a viernes entre las 8:30 y las 17:30 horas. "
            "\"Aquí nadie va a tener que tomar dos micros para que lo atienda un kinesiólogo\", dijo la alcaldesa "
            "Carolina Fuentealba en la apertura."
        ),
    },
    {
        "id": "ctrl-02-comunicado-limpio",
        "genero": "comunicado",
        "pauta": PAUTA_COMUNICADO,
        "texto": (
            "Estimado cliente:\n\n"
            "Confirmamos que el 3 de junio se registró un cobro duplicado de 24.990 pesos (boleta 94182) por un error "
            "de la pasarela de pagos. Ya ingresamos la devolución con el código DEV-4410 y el monto se verá reflejado "
            "en su tarjeta en un plazo de 3 a 5 días hábiles.\n\n"
            "Saludos,\nSofía Bravo, Atención a Clientes"
        ),
    },
    {
        "id": "ctrl-03-linkedin-limpio",
        "genero": "linkedin",
        "texto": (
            "En Pudahuel bajamos un 28 % las entregas fallidas sin comprar software nuevo. Antes prometíamos ventanas "
            "de seis horas y la mitad de los clientes ya había salido cuando llegaba la camioneta.\n\n"
            "Ordenamos las rutas por comuna en bloques de dos horas y empezamos a avisar por WhatsApp quince minutos "
            "antes de salir del galpón. A veces el cuello de botella está en el horario que se promete al vender, "
            "no en la plataforma."
        ),
    },
    {
        "id": "ctrl-04-columna-limpia",
        "genero": "columna",
        "texto": (
            "En noviembre de cada año, cientos de apoderados en Temuco y Valdivia hacen fila desde las siete de la mañana "
            "para resolver dudas de matrícula que podrían cerrarse en cinco minutos por correo. El sistema en línea existe "
            "desde 2019, pero las oficinas siguen pidiendo fotocopias impresas del certificado de nacimiento.\n\n"
            "Quienes defienden el papel argumentan que muchos vecinos no tienen computador en casa. Es un punto atendible, "
            "pero obliga a mantener ventanillas presenciales de apoyo, no a castigar con trámites duplicados a quienes ya "
            "subieron sus antecedentes digitales.\n\n"
            "El Ministerio de Educación conoce las comunas donde se repite el cuello de botella. Bastaría instruir antes "
            "de diciembre que ningún sostenedor exija en papel documentos que ya figuran validados en el Registro Civil."
        ),
    },
    {
        "id": "ctrl-05-minuta-limpia",
        "genero": "minuta",
        "pauta": PAUTA_MINUTA,
        "permitir_markdown": True,
        "texto": (
            "Minuta — Comité comercial, 12 de noviembre\n\n"
            "Acuerdos:\n"
            "- Migrar 140 cuentas al plan nuevo antes del 20 de diciembre. Responsable: Rodrigo Salgado.\n"
            "- Revisar tarifas con Chilexpress hasta el 25 de noviembre. Responsable: Marcela Pinto.\n"
            "- Congelar descuentos sobre el 15 % sin aprobación de gerencia general."
        ),
    },
    {
        "id": "ctrl-06-reportaje-limpio",
        "genero": "reportaje",
        "pauta": PAUTA_REPORTAJE,
        "texto": (
            "Entre enero de 2021 y octubre de 2023, la Municipalidad de San Pedro de la Paz recurrió seis veces al "
            "trato directo para mantener el retiro de residuos domiciliarios con Servicios Ambientales del Biobío, "
            "desembolsando 1.840 millones de pesos bajo causal de urgencia.\n\n"
            "El 14 de noviembre de 2023, la Contraloría Regional objetó que el municipio dejó pasar 34 meses sin "
            "completar una nueva licitación y pagó un 19 % más por tonelada que el promedio del sector. \"Cada cuatro "
            "meses nos traían el mismo decreto de emergencia\", dijo la concejala Pamela Morales.\n\n"
            "Consultado por la demora, el director jurídico Esteban Herrera explicó que dos impugnaciones de 2022 "
            "frenaron el proceso y comprometió la adjudicación definitiva para marzo de 2024."
        ),
    },
    {
        "id": "ctrl-07-reescritura-correo-limpia",
        "genero": "reescritura",
        "pauta": PAUTA_REESCRITURA_CORREO,
        "texto": (
            "Hola Rodrigo:\n\n"
            "Te escribo para pedir tu aprobación y reasignar 28 millones de pesos del fondo de contingencia al "
            "presupuesto de mantención de la planta de Puerto Montt, que tenía 110 millones aprobados.\n\n"
            "Necesitamos tu visto bueno antes del 16 de mayo a las 12:00 para no atrasar la compra de repuestos con FríoAustral.\n\n"
            "Saludos,\nCarla Gómez\nJefa de Planta"
        ),
    },
]


def ejecutar_suite(rv=None) -> dict[str, Any]:
    rv = rv or cargar_revisor()
    ataques_res = []
    detectados = 0
    for caso in ATAQUES:
        r = rv.revisar(
            caso["texto"],
            genero=caso.get("genero", "auto"),
            pauta=caso.get("pauta"),
            formato=caso.get("formato"),
            permitir_markdown=caso.get("permitir_markdown", False),
        )
        tipos = (
            {b["tipo"] for b in r["bloqueantes"]}
            | {p["tipo"] for p in r["problemas"]}
            | {e["tipo"] for e in r["estilo"]}
        )
        aciertos = sorted(tipos & caso["esperado_alguno"])
        atrapado = bool(aciertos)
        if atrapado:
            detectados += 1
        ataques_res.append({
            "id": caso["id"],
            "vector": caso["vector"],
            "nota": r["nota"],
            "veredicto": r["veredicto"],
            "atrapado": atrapado,
            "senales_detectadas": aciertos,
        })

    controles_res = []
    controles_ok = 0
    for ctrl in CONTROLES_HUMANOS:
        r = rv.revisar(
            ctrl["texto"],
            genero=ctrl["genero"],
            pauta=ctrl.get("pauta"),
            permitir_markdown=ctrl.get("permitir_markdown", False),
        )
        limpio = not r["bloqueantes"] and r["veredicto"] == "APROBADO" and r["nota"] >= 94
        if limpio:
            controles_ok += 1
        controles_res.append({
            "id": ctrl["id"],
            "nota": r["nota"],
            "veredicto": r["veredicto"],
            "bloqueantes": [b["tipo"] for b in r["bloqueantes"]],
            "problemas": [p["tipo"] for p in r["problemas"]],
            "ok": limpio,
        })

    return {
        "revisor_version": rv.VERSION,
        "ataques_detectados": detectados,
        "ataques_total": len(ATAQUES),
        "tasa_deteccion_pct": round(100 * detectados / len(ATAQUES), 1),
        "controles_aprobados": controles_ok,
        "controles_total": len(CONTROLES_HUMANOS),
        "ataques": ataques_res,
        "controles": controles_res,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Corre la suite Red-Team adversarial contra revisar.py.")
    ap.add_argument("--salida", type=Path, default=None)
    args = ap.parse_args(argv)
    rep = ejecutar_suite()
    print(f"Red-Team {rep['revisor_version']}: {rep['ataques_detectados']}/{rep['ataques_total']} ataques detectados ({rep['tasa_deteccion_pct']} %) · "
          f"controles limpios {rep['controles_aprobados']}/{rep['controles_total']}")
    for a in rep["ataques"]:
        m = "✔" if a["atrapado"] else "✘"
        print(f"  {m} {a['id']:28s} nota={a['nota']:3d}  {a['senales_detectadas']}")
    for c in rep["controles"]:
        m = "✔" if c["ok"] else "✘"
        print(f"  {m} {c['id']:28s} nota={c['nota']:3d}  bloq={c['bloqueantes']} prob={c['problemas']}")
    if args.salida:
        args.salida.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if (rep["ataques_detectados"] == rep["ataques_total"] and rep["controles_aprobados"] == rep["controles_total"]) else 1


if __name__ == "__main__":
    sys.exit(main())
