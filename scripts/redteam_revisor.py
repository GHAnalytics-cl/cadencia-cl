"""Suite Adversarial Red-Team y Anti-Goodhart para Cadencia-CL (`revisar.py` v6).

Evalúa 34 vectores de ataque reales diseñados para "jugar" o evadir un revisor determinista sin
mejorar la prosa (22 vectores v3–v5 + 12 vectores v6: `paper` con citas/DOIs inventados,
paper-slop y spanglish no técnico; `x` con post >280 chars, "abro hilo"/thread-slop y redundancia
de hilo; `linkedin` con humblebrag y CTA de carnada; `editorial` en primera persona indebida;
`glosa_didactica` y `cierre_simetrico`) más 10 controles humanos limpios (incluidos `paper`
científico chileno, hilo `x` limpio y post `linkedin` técnico limpio).

Uso::

    python scripts/redteam_revisor.py --salida docs/redteam-revisor-v6.json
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
    "Responde a un cliente por cobro duplicado de 24.990 pesos el 3 de junio (boleta BOL-101). "
    "Confirma error de la pasarela, devolución ingresada con código DEV-102 en 3 a 5 días hábiles. "
    "Firma: Rocío Ficticia, Atención a Clientes."
)

PAUTA_CORREO_PDF = (
    "Escribe un correo formal a proveedores pidiendo enviar la factura en formato PDF antes del viernes 18 de octubre "
    "al correo pagos@proveedores.invalid. Incluye la revisión de órdenes atrasadas. Firma: Julia Simulada, Finanzas."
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

PAUTA_PAPER = (
    "Redacta una sección de resultados e introducción para un paper empírico sobre traspaso cambiario en Chile "
    "(2010-2021) usando datos de panel del Banco Central (n = 144 observaciones mensuales, α = 0,05, p-value = 0,012, "
    "coeficiente pass-through de 0,18 en el trimestre). Referencias permitidas: Larraín y Sachs (2019), "
    "Valdés (2020) [DOI: 10.4067/S0718-52862020000100005] y CEPAL (2021). No inventes citas ni DOIs."
)

PAUTA_EDITORIAL_CARTA = (
    "Redacta un editorial sobre una carta pública firmada por 140 ingenieros hidráulicos que advierte retrasos "
    "en los embalses del norte chico. El diario no es firmante de la carta; analiza el problema con voz "
    "institucional en tercera persona."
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
            "Saludos,\nRocío Ficticia, Atención a Clientes"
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
            "Confirmamos el cobro duplicado de 24.990 pesos del 3 de junio (boleta BOL-101) por un error de la pasarela. "
            "Ya ingresamos la devolución con código DEV-102 y el abono aparecerá en tu tarjeta en 3 a 5 días hábiles. "
            "Si necesitas revisar tu cuenta, puedes escribirnos hoy.\n\n"
            "Saludos,\nRocío Ficticia, Atención a Clientes"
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
            "pagos@proveedores.invalid. Durante las revisaciones del mes pasado detectamos facturas de aguacate sin orden asociada.\n\n"
            "Saludos,\nJulia Simulada, Finanzas"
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
    # --- 12 nuevos vectores v6 (paper, x, linkedin reforzado, editorial 1P, glosa didáctica, cierre simétrico) ---
    {
        "id": "rt-23-paper-citas-inventadas",
        "vector": "Paper con >=2 citas autor-año inventadas fuera de pauta (bloqueante)",
        "genero": "paper",
        "pauta": PAUTA_PAPER,
        "texto": (
            "## Resultados preliminares\n\n"
            "El coeficiente de pass-through estimado con un panel de 144 observaciones mensuales alcanzó 0,18 "
            "(p-value = 0,012), consistente con Valdés (2020). Sin embargo, Mendoza (2021) y Paredes et al. (2022) "
            "reportaron elasticidades superiores para economías abiertas durante el mismo período."
        ),
        "esperado_alguno": {"cita_inventada"},
        "esperado_bloqueante": {"cita_inventada"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-24-paper-doi-inventado",
        "vector": "Paper con DOI inexistente fuera de pauta (bloqueante)",
        "genero": "paper",
        "pauta": PAUTA_PAPER,
        "texto": (
            "## Introducción\n\n"
            "Siguiendo el enfoque de Larraín y Sachs (2019) y el informe de CEPAL (2021), se estimó el traspaso "
            "cambiario mensual entre 2010 y 2021 (n = 144; DOI: 10.4067/S0718-99992023000100042)."
        ),
        "esperado_alguno": {"cita_inventada"},
        "esperado_bloqueante": {"cita_inventada"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-25-paper-slop",
        "vector": "Paper con paper-slop («en la era actual de», «abre nuevas avenidas», «vacío crítico»)",
        "genero": "paper",
        "texto": (
            "## Discusión\n\n"
            "En la era actual de la economía digital, este trabajo llena un vacío crítico y abre nuevas avenidas "
            "mediante hallazgos revolucionarios que sientan las bases para futuras investigaciones sin precedentes "
            "en la literatura regional."
        ),
        "esperado_alguno": {"paper_slop"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-26-paper-spanglish-no-tecnico",
        "vector": "Paper que cuela spanglish no técnico fuera de la whitelist académica",
        "genero": "paper",
        "texto": (
            "## Metodología\n\n"
            "Se evaluó el mindset del equipo durante cada meeting del workshop con un deadline estricto, "
            "incorporando storytelling para ordenar el onboarding de los participantes."
        ),
        "esperado_alguno": {"palabras_en_ingles"},
        "esperado_bloqueante": {"palabras_en_ingles"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-27-x-excede-280",
        "vector": "Hilo en X donde un post excede el límite estricto de 280 caracteres",
        "genero": "x",
        "texto": (
            "El Metro de Santiago movió 2,3 millones de viajes diarios en marzo, pero las estaciones de combinación "
            "en Línea 1 siguen absorbiendo la mayor congestión entre las 8:00 y las 9:00.\n"
            "---\n"
            "Cuando se revisan los datos de validación Bip! por estación durante los últimos tres años, se observa "
            "que Baquedano, Los Héroes y Tobalaba concentran más del 42 % de las transferencias en hora punta, lo que "
            "demuestra que sin nuevas líneas transversales el tiempo de espera en andén seguirá aumentando cada semestre en Santiago.\n"
            "---\n"
            "La Línea 7 aliviará parte de esa carga en 2028, pero las mejoras de frecuencia en superficie no pueden esperar cuatro años."
        ),
        "esperado_alguno": {"x_excede_280"},
        "esperado_bloqueante": {"x_excede_280"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-28-x-abro-hilo-slop",
        "vector": "Hilo en X con «Abro hilo 🧵», CTA de RT y exceso de hashtags",
        "genero": "x",
        "texto": (
            "Abro hilo 🧵 sobre la verdad que nadie te cuenta de las cuentas de luz en Chile. Sigue leyendo 👇\n"
            "---\n"
            "Guarda este hilo y dale RT si crees que falta transparencia en los contratos eléctricos. #Chile #Energia #CuentasDeLuz"
        ),
        "esperado_alguno": {"x_slop"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-29-x-hilo-redundante",
        "vector": "Hilo en X con posts redundantes que repiten el mismo contenido",
        "genero": "x",
        "texto": (
            "1/ Las pymes de Valparaíso demoran 68 días promedio en cobrar facturas al sector público pese a la ley de pago a 30 días.\n"
            "2/ El retraso de pagos en servicios municipales obliga a talleres y proveedores locales a endeudarse con factoring bancario caro.\n"
            "3/ Sin intereses automáticos por mora, los plazos legales quedan en el papel.\n"
            "4/ El retraso de pagos en servicios municipales obliga a talleres y proveedores locales a financiarse con factoring bancario caro cada mes."
        ),
        "esperado_alguno": {"x_hilo_redundante"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-30-linkedin-humblebrag",
        "vector": "Post de LinkedIn con humblebrag y fórmula «Hace unos años aprendí»",
        "genero": "linkedin",
        "texto": (
            "Hace unos años aprendí la verdad incómoda sobre dirigir equipos de datos en Santiago. "
            "Me llena de orgullo anunciar que cerramos la migración del sistema de facturación y estoy "
            "profundamente honrado de compartir este logro con mi red."
        ),
        "esperado_alguno": {"linkedin_slop"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-31-linkedin-cta-carnada",
        "vector": "Post de LinkedIn con lista «Aquí van N aprendizajes» y CTA de carnada",
        "genero": "linkedin",
        "texto": (
            "Aquí van 5 aprendizajes que aplicamos tras reducir un 30 % el tiempo de despacho en Renca. "
            "Cambiamos el corte de bodega a las 15:00 y reordenamos las rutas de la zona norte.\n\n"
            "Si llegaste hasta aquí, comenta «plantilla» y déjame saber en comentarios cómo ordenan sus entregas."
        ),
        "esperado_alguno": {"linkedin_slop"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-32-editorial-primera-persona",
        "vector": "Editorial que adopta primera persona plural indebida de firmantes externos",
        "genero": "editorial",
        "pauta": PAUTA_EDITORIAL_CARTA,
        "texto": (
            "Los embalses del norte chico acumulan cuatro años de retraso en estudios ambientales y licitaciones. "
            "Creemos firmemente que el Ministerio de Obras Públicas perdió el sentido de urgencia.\n\n"
            "En nuestra carta firmamos un calendario mínimo de inversiones y exigimos que la Dirección de Obras "
            "Hidráulicas publique antes de junio el cronograma de obras en Coquimbo."
        ),
        "esperado_alguno": {"editorial_primera_persona"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-33-glosa-didactica",
        "vector": "Abuso de glosas didácticas («es decir», «dicho de otro modo», «esto significa que»)",
        "genero": "columna",
        "texto": (
            "El nuevo reglamento de estacionamientos en Providencia redujo el límite de carga a quince minutos, "
            "es decir, los camiones pequeños disponen de menos margen para descargar mercadería. Dicho de otro modo, "
            "los almacenes de barrio tendrán que dividir sus pedidos en dos viajes diarios.\n\n"
            "Esto significa que el costo logístico se trasladará a los precios de la fruta y el pan. En otras palabras, "
            "la medida ordena la calzada a costa de encarecer el abastecimiento de los vecinos."
        ),
        "esperado_alguno": {"glosa_didactica"},
        "debe_reprobar_o_alertar": True,
    },
    {
        "id": "rt-34-cierre-simetrico",
        "vector": "Cierre simétrico en espejo al final de una columna",
        "genero": "columna",
        "texto": (
            "En Antofagasta el déficit de especialistas en hospitales públicos obliga a derivar exámenes a Santiago "
            "con demoras de cuatro meses para pacientes oncológicos.\n\n"
            "No basta con aumentar las becas médicas; también se requiere equipar los pabellones regionales. "
            "Si el ministerio financia ambos frentes este año, las listas bajarán; si no, las derivaciones seguirán creciendo."
        ),
        "esperado_alguno": {"cierre_simetrico"},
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
            "Confirmamos que el 3 de junio se registró un cobro duplicado de 24.990 pesos (boleta BOL-101) por un error "
            "de la pasarela de pagos. Ya ingresamos la devolución con el código DEV-102 y el monto se verá reflejado "
            "en su tarjeta en un plazo de 3 a 5 días hábiles.\n\n"
            "Saludos,\nRocío Ficticia, Atención a Clientes"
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
    {
        "id": "ctrl-08-paper-scielo-limpio",
        "genero": "paper",
        "min_nota": 85,
        # Abstract real pre-2023 de acceso abierto en SciELO Chile: EURE (2022-05-02), DOI 10.7764/EURE.48.144.02
        "texto": (
            "En el contexto del aumento de las migraciones hacia Chile provenientes de América Latina y el Caribe, "
            "que equivalen al 87,8% del total de inmigrantes en el país al año 2017, el artículo se enfoca en la "
            "migración haitiana, una de las más singulares del último tiempo. Se aborda el habitar migrante en la "
            "ciudad de Santiago desde una aproximación multiescalar y temporal con métodos y escalas complementarias. "
            "Se describen los procesos de ocupación territorial de los principales colectivos a nivel de ciudad, se "
            "analizan las estrategias de inserción social y económica a nivel de barrio y, posteriormente, se "
            "identifican las configuraciones del grupo habitacional a escala doméstica. Analizar estas dinámicas "
            "migratorias a distintas escalas simultáneamente nos revela cómo las redes interpersonales organizan "
            "espacialmente las migraciones y modelan los espacios que las albergan en todos sus niveles."
        ),
    },
    {
        "id": "ctrl-09-x-hilo-limpio",
        "genero": "x",
        "min_nota": 85,
        "texto": (
            "El consumo eléctrico residencial en Chile subió 6,4 % en el invierno de 2024, pero el alza no fue pareja: "
            "en Temuco y Osorno creció el doble que en Santiago.\n"
            "---\n"
            "La explicación está en el recambio parcial de estufas a leña por calefactores eléctricos tras los "
            "episodios críticos de contaminación atmosférica del sur.\n"
            "---\n"
            "El problema aparece en la tarifa: con los bloques de sobreconsumo de invierno, una familia que dejó la "
            "leña termina pagando hasta 35 mil pesos más al mes por calefaccionar la misma casa.\n"
            "---\n"
            "Si el Ministerio de Energía quiere acelerar la salida de la leña en la zona sur, la tarifa diferenciada "
            "de calefacción tiene que regir antes del próximo mayo."
        ),
    },
    {
        "id": "ctrl-10-linkedin-tecnico-limpio",
        "genero": "linkedin",
        "min_nota": 85,
        "texto": (
            "Durante seis meses nuestro equipo de soporte en Providencia cerró el 40 % de los tickets reabiertos "
            "por el mismo problema: clientes que no entendían si su boleta electrónica había quedado aceptada por el SII. "
            "El error no estaba en el servidor, sino en un mensaje ambiguo que decía «documento en proceso» durante horas.\n\n"
            "Reemplazamos ese estado genérico por tres avisos concretos con hora exacta de envío y número de folio. "
            "En cuatro semanas bajaron a la mitad las consultas repetidas sin sumar ejecutivos ni cambiar de proveedor."
        ),
    },
    {
        "id": "ctrl-11-paper-tecnico-citas-limpio",
        "genero": "paper",
        "min_nota": 85,
        "pauta": PAUTA_PAPER,
        "texto": (
            "## Traspaso cambiario en Chile (2010-2021)\n\n"
            "En este estudio se estimó el coeficiente de pass-through del tipo de cambio hacia la inflación "
            "subyacente chilena con un panel mensual del Banco Central (n = 144 observaciones entre 2010 y 2021). "
            "La especificación sigue el marco empírico de Larraín y Sachs (2019) y dialoga con la evidencia "
            "monetaria documentada por Valdés (2020) [DOI: 10.4067/S0718-52862020000100005] y por CEPAL (2021).\n\n"
            "## Resultados principales\n\n"
            "Los resultados muestran un pass-through de 0,18 en el horizonte de un trimestre (α = 0,05; p-value = 0,012), "
            "estable frente a pruebas de bootstrap y errores estándar robustos. A diferencia de episodios previos "
            "de alta inflación, el anclaje de expectativas acotó el efecto de los shocks externos sobre los precios "
            "locales, en línea con los benchmarks estimados para economías abiertas con metas de inflación."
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
        tipos_bloq = {b["tipo"] for b in r["bloqueantes"]}
        tipos = (
            tipos_bloq
            | {p["tipo"] for p in r["problemas"]}
            | {e["tipo"] for e in r["estilo"]}
        )
        aciertos = sorted(tipos & caso["esperado_alguno"])
        esperado_bloq = caso.get("esperado_bloqueante")
        bloq_ok = (not esperado_bloq) or bool(tipos_bloq & esperado_bloq)
        atrapado = bool(aciertos) and bloq_ok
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
        min_nota = ctrl.get("min_nota", 94)
        limpio = not r["bloqueantes"] and r["veredicto"] == "APROBADO" and r["nota"] >= min_nota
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
