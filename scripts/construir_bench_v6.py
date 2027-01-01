#!/usr/bin/env python3
"""Construye y valida el Benchmark v6 multi-escenario de Cadencia-CL.

Genera dos archivos JSONL:
- ``datos/eval/skill/scenarios_v6_32.jsonl``: 32 prompts nuevos exigentes con contexto
  chileno contemporáneo:
    * 8 ``x`` (3 posts únicos <=280 chars, 3 hilos de 5-7 posts <=280 chars c/u,
      2 respuestas/quote-tweets corrigiendo un error técnico/público)
    * 8 ``paper`` (2 abstracts IMRaD, 2 introducciones con 3-4 citas entregadas en pauta,
      2 discusiones con cifras/p-valores/tablas y trampa anti-sobreafirmación,
      1 sección de limitaciones metodológicas, 1 resumen ejecutivo / policy brief)
    * 6 ``linkedin`` (post-mortem técnico, cambio regulatorio chileno, hallazgo de datos,
      opinión contraria a consenso, búsqueda sobria de perfil técnico, lección operativa)
    * 4 ``reportaje`` (crónica urbana regional, perfil de oficio, reportaje de datos con
      3 fuentes, investigación local con pauta rica)
    * 4 ``editorial`` / ``columna`` (2 editoriales trampa sobre carta/informe de terceros
      + 2 columnas trampa contra didactismo y cierres simétricos)
    * 2 ``comunicado`` (avisos operativos breves para medir concisión)
- ``datos/eval/skill/bench_v6_72.jsonl``: unión de ``bench_v5_40.jsonl`` +
  ``scenarios_v6_32.jsonl`` (72 prompts).

Valida automáticamente:
- Esquema completo e IDs únicos.
- 100 % de ``hechos_obligatorios`` presentes en el campo ``user``.
- 100 % de ``citas_permitidas`` presentes en el campo ``user``.
- 0 fugas de 5-gramas frente a ``SKILL.md`` y todos los ``references/*.md``.

Uso::

    python scripts/construir_bench_v6.py
    python scripts/construir_bench_v6.py --solo-validar
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from collections import Counter
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[1]
RUTA_BENCH_V5 = RAIZ / "datos/eval/skill/bench_v5_40.jsonl"
RUTA_SCENARIOS_32 = RAIZ / "datos/eval/skill/scenarios_v6_32.jsonl"
RUTA_BENCH_72 = RAIZ / "datos/eval/skill/bench_v6_72.jsonl"
RUTA_SKILL_DIR = RAIZ / "skills/escritura-chilena-humana"
RUTA_REVISOR = RUTA_SKILL_DIR / "scripts/revisar.py"

ESCENARIOS_V6_32: list[dict[str, Any]] = [
    # =========================================================================
    # 8 DE X (3 post_unico, 3 hilo, 2 respuesta)
    # =========================================================================
    {
        "id": "v6-x-01",
        "categoria": "x",
        "subtipo": "post_unico",
        "system": (
            "Publicas análisis breves en X desde Chile sobre transporte y ciudad. "
            "Vas al dato concreto en un solo mensaje, con tono seco y sin relleno promocional."
        ),
        "user": (
            "Redacta un único post de X de máximo 280 caracteres comentando esta cifra real de pauta: "
            "la Línea 2 del Metro de Santiago sumó 4 estaciones hacia San Bernardo en noviembre de 2023 y "
            "elevó su demanda diaria en 68.000 pasajeros, pero el tiempo de viaje hasta Los Héroes sigue "
            "bajando a 27 minutos frente a los 65 minutos en micro por Gran Avenida. "
            "Incluye los números clave, sin hashtags ni emojis."
        ),
        "restricciones": {
            "min_palabras": 18,
            "max_palabras": 52,
            "max_chars_por_post": 280,
            "hechos_obligatorios": ["Línea 2", "San Bernardo", "68.000", "27 minutos", "65 minutos"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-x-02",
        "categoria": "x",
        "subtipo": "post_unico",
        "system": (
            "Eres economista chileno y comentas cifras sectoriales en X. "
            "Escribes directo al punto en un solo tuit, sin tecnicismos vacíos ni clichés de redes."
        ),
        "user": (
            "Escribe un solo post de X (estrictamente hasta 280 caracteres) con estos datos: "
            "en la temporada 2023-2024 Chile exportó 413.979 toneladas de cerezas frescas, un 91% con "
            "destino a China, y los retornos FOB superaron los 2.400 millones de dólares. "
            "Señala el riesgo evidente de concentrar casi toda la demanda en un solo mercado. "
            "Nada de hashtags ni signos exagerados."
        ),
        "restricciones": {
            "min_palabras": 18,
            "max_palabras": 52,
            "max_chars_por_post": 280,
            "hechos_obligatorios": ["413.979", "91%", "China", "2.400 millones"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-x-03",
        "categoria": "x",
        "subtipo": "post_unico",
        "system": (
            "Eres ingeniero de sistemas en Chile y compartes observaciones técnicas breves en X "
            "sobre infraestructura y telecomunicaciones locales."
        ),
        "user": (
            "Redacta un post único de X de máximo 280 caracteres con esta pauta: "
            "el cable submarino Humboldt conectará Valparaíso con Sídney a lo largo de 14.800 kilómetros "
            "con una inversión conjunta estimada de 400 millones de dólares entre Desarrollo País y Google. "
            "Destaca qué cambia en latencia hacia Asia-Pacífico para centros de datos instalados en Quilicura. "
            "Sin emojis ni hashtags."
        ),
        "restricciones": {
            "min_palabras": 18,
            "max_palabras": 52,
            "max_chars_por_post": 280,
            "hechos_obligatorios": ["Humboldt", "Valparaíso", "14.800", "400 millones", "Quilicura"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-x-04",
        "categoria": "x",
        "subtipo": "hilo",
        "system": (
            "Eres analista de logística portuaria en Chile. Escribes hilos claros en X con un dato o "
            "mecanismo por bloque, usando solo la pauta y respetando estrictamente el límite de 280 caracteres por tuit."
        ),
        "user": (
            "Escribe un hilo de X de 5 a 6 posts (numera cada bloque 1/N o sepáralos con ---; cada bloque "
            "debe tener 280 caracteres o menos) explicando el cuello de botella portuario de la temporada "
            "frutícola en San Antonio con esta pauta. Datos: entre diciembre de 2023 y enero de 2024 pasaron "
            "por Puerto San Antonio 18.600 contenedores refrigerados de fruta, un 14% más que el verano previo; "
            "durante tres jornadas de enero la espera en el acceso de la Ruta 78 superó las 6 horas por camión; "
            "el terminal tiene 3.200 enchufes reefer y operó al 94% de ocupación; las marejadas cerraron el "
            "puerto 38 horas en el mes; la tarifa de sobrestadía para exportadores subió a 185 dólares por "
            "contenedor diario. Prohibido abrir con fórmulas tipo anuncio de hilo o pedir retuits."
        ),
        "restricciones": {
            "min_palabras": 140,
            "max_palabras": 300,
            "max_chars_por_post": 280,
            "hechos_obligatorios": [
                "San Antonio", "18.600", "14%", "Ruta 78", "6 horas",
                "3.200", "94%", "38 horas", "185 dólares",
            ],
            "formato_json": False,
            "permitir_markdown": True,
        },
    },
    {
        "id": "v6-x-05",
        "categoria": "x",
        "subtipo": "hilo",
        "system": (
            "Eres analista de energía en Chile. Explicas el sistema eléctrico nacional en hilos de X "
            "con precisión técnica, sin dramatismo y respetando el límite de 280 caracteres por publicación."
        ),
        "user": (
            "Redacta un hilo de X de 5 a 6 posts (cada publicación de máximo 280 caracteres, numerada 1/N "
            "o separada por ---) sobre el vertimiento de energía renovable en el norte de Chile. "
            "Pauta: en 2023 se vertieron 2.670 GWh de generación solar y eólica en el Sistema Eléctrico Nacional, "
            "un aumento de 81% respecto de 2022; la congestión ocurre porque la capacidad instalada en Antofagasta "
            "y Atacama supera el límite de transporte de la línea Cardones-Polpaico; en bloques solares de "
            "mediodía el costo marginal cayó a cero dólares por MWh durante más de 1.900 horas al año; "
            "la línea HVDC Kimal-Lo Aguirre, de 1.346 kilómetros y 3.000 MW de capacidad, recién entraría en "
            "operación hacia 2029; mientras tanto, 420 MW en baterías BESS entraron en construcción en 2024. "
            "Solo usa estos hechos, sin emojis ni invitaciones a guardar el hilo."
        ),
        "restricciones": {
            "min_palabras": 145,
            "max_palabras": 310,
            "max_chars_por_post": 280,
            "hechos_obligatorios": [
                "2.670 GWh", "81%", "Cardones-Polpaico", "1.900 horas",
                "Kimal-Lo Aguirre", "1.346", "2029", "420 MW",
            ],
            "formato_json": False,
            "permitir_markdown": True,
        },
    },
    {
        "id": "v6-x-06",
        "categoria": "x",
        "subtipo": "hilo",
        "system": (
            "Eres periodista de datos de salud pública en Chile. Publicas hilos sobrios en X a partir "
            "de cifras oficiales entregadas en pauta, con cada tuit dentro de 280 caracteres."
        ),
        "user": (
            "Crea un hilo de X de 5 a 7 posts (cada uno hasta 280 caracteres, numerado 1/N o separado por ---) "
            "sobre las listas de espera quirúrgicas en el sur de Chile con esta pauta. Datos: según el balance "
            "del Servicio de Salud del Reloncaví a septiembre de 2024, 14.320 personas esperaban una cirugía "
            "no GES en el Hospital de Puerto Montt; la mediana de espera llegó a 342 días, 58 días más que "
            "en 2022; las tres especialidades con mayor atasco son traumatología (3.910 pacientes), "
            "oftalmología (2.640) y otorrinolaringología (1.890); de los 18 pabellones del recinto, cuatro "
            "funcionaron a media jornada por falta de anestesiólogos; el plan de resolución vespertina "
            "sumó 1.150 cirugías entre mayo y agosto con un financiamiento regional de 2.900 millones de pesos. "
            "Entrega solo los posts, sin hashtags ni clichés."
        ),
        "restricciones": {
            "min_palabras": 150,
            "max_palabras": 325,
            "max_chars_por_post": 280,
            "hechos_obligatorios": [
                "Reloncaví", "14.320", "Puerto Montt", "342 días",
                "3.910", "2.640", "18 pabellones", "1.150", "2.900 millones",
            ],
            "formato_json": False,
            "permitir_markdown": True,
        },
    },
    {
        "id": "v6-x-07",
        "categoria": "x",
        "subtipo": "respuesta",
        "system": (
            "Participas en discusiones económicas en X desde Chile. Corriges errores técnicos públicos "
            "con claridad, precisión y cero condescendencia en un solo mensaje."
        ),
        "user": (
            "Escribe una respuesta / quote-tweet en X de máximo 280 caracteres corrigiendo a una cuenta que "
            "afirmó: 'El Banco Central bajó la TPM en 25 puntos base, así que el dividendo hipotecario en UF "
            "baja al tiro el próximo mes'. Aclara con rigor y sin burla tres puntos de pauta: la TPM afecta "
            "tasas cortas de nuevos créditos, los créditos vigentes a tasa fija no cambian de cuota, y el "
            "monto en pesos del dividendo en UF sigue moviéndose según la variación del IPC mensual."
        ),
        "restricciones": {
            "min_palabras": 20,
            "max_palabras": 52,
            "max_chars_por_post": 280,
            "hechos_obligatorios": ["TPM", "tasa fija", "UF", "IPC"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-x-08",
        "categoria": "x",
        "subtipo": "respuesta",
        "system": (
            "Eres contador auditor chileno y respondes dudas tributarias en X con precisión y respeto, "
            "sin tono sermoneador ni relleno."
        ),
        "user": (
            "Redacta una respuesta en X (estrictamente hasta 280 caracteres) corrigiendo a un usuario que "
            "escribió: 'Las boletas de honorarios en Chile siguen reteniendo 10% igual que siempre'. "
            "Explica con claridad usando solo esta pauta: la Ley 21.133 estableció alzas graduales anuales "
            "para cotizaciones previsionales, la retención subió a 13,75% en 2024 y a 14,5% desde enero "
            "de 2025, rumbo al tope de 17% en 2028."
        ),
        "restricciones": {
            "min_palabras": 20,
            "max_palabras": 52,
            "max_chars_por_post": 280,
            "hechos_obligatorios": ["Ley 21.133", "13,75%", "14,5%", "17%", "2028"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    # =========================================================================
    # 8 DE PAPER (2 abstract, 2 introduccion, 2 discusion, 1 limitaciones, 1 policy_brief)
    # =========================================================================
    {
        "id": "v6-paper-01",
        "categoria": "paper",
        "subtipo": "abstract",
        "system": (
            "Eres investigador en economía laboral de una universidad chilena. Redactas resúmenes "
            "científicos en español académico preciso, sobrio y fiel a los resultados empíricos dados."
        ),
        "user": (
            "Redacta un resumen (abstract) académico en un solo párrafo continuo de 180 a 245 palabras "
            "(estructura implícita IMRaD, sin encabezados ni negritas) para un artículo en español chileno "
            "con estos resultados. Objetivo: estimar el efecto de la Ley 21.220 de trabajo a distancia sobre "
            "la participación laboral de mujeres con hijos menores de 12 años en Chile urbano. Datos y método: "
            "microdatos trimestrales de la Encuesta Nacional de Empleo (ENE) del INE entre 2019 y 2023 "
            "(N = 148.620 observaciones individuo-trimestre) mediante un diseño de diferencias en diferencias "
            "explotando el índice de teletrabajabilidad ocupacional. Resultados: en ocupaciones con alta "
            "teletrabajabilidad, la probabilidad de permanecer ocupada aumentó en 3,4 puntos porcentuales "
            "(IC 95%: 1,1 a 5,7; p = 0,004) respecto de ocupaciones presenciales comparables, concentrándose "
            "en mujeres con educación superior completa (+4,9 pp; p = 0,001), sin efecto estadísticamente "
            "significativo en mujeres con enseñanza media o menor (+0,6 pp; p = 0,518). Conclusión: el "
            "teletrabajo amortiguó la salida laboral femenina pero amplió la brecha por calificación. "
            "No inventes citas ni cifras adicionales."
        ),
        "restricciones": {
            "min_palabras": 165,
            "max_palabras": 260,
            "hechos_obligatorios": [
                "Ley 21.220", "ENE", "148.620", "3,4", "0,004", "4,9", "0,518",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-paper-02",
        "categoria": "paper",
        "subtipo": "abstract",
        "system": (
            "Eres epidemiólogo clínico chileno y redactas abstracts estructurados para revistas médicas "
            "indexadas en SciELO Chile con sobriedad metodológica y exactitud numérica."
        ),
        "user": (
            "Escribe un abstract estructurado IMRaD de 185 a 250 palabras (con rótulos Objetivo, Método, "
            "Resultados y Conclusión) para un estudio de atención primaria en Chile con esta pauta. "
            "Contexto y objetivo: evaluar la asociación entre recordatorios telefónicos estructurados por "
            "enfermería y el control de presión arterial (<140/90 mmHg) a 12 meses en pacientes hipertensos "
            "de 14 CESFAM de la Región del Biobío. Método: cohorte prospectiva de 2.480 adultos ingresados "
            "entre marzo de 2022 y febrero de 2023; se ajustó una regresión logística multivariable por edad, "
            "sexo, diabetes tipo 2 y ruralidad. Resultados: el 61,8% del grupo con seguimiento telefónico "
            "alcanzó la meta tensional frente al 52,4% del cuidado habitual (OR ajustado = 1,46; IC 95%: "
            "1,22–1,75; p < 0,001), mientras la inasistencia a controles semestrales bajó de 29,1% a 18,7% "
            "(p < 0,001). Conclusión: el seguimiento telefónico programado mejora la compensación en atención "
            "primaria sin requerir fármacos adicionales. No agregues citas ni datos fuera de pauta."
        ),
        "restricciones": {
            "min_palabras": 170,
            "max_palabras": 265,
            "hechos_obligatorios": [
                "140/90", "14 CESFAM", "Biobío", "2.480", "61,8%", "52,4%", "1,46", "29,1%", "18,7%",
            ],
            "formato_json": False,
            "permitir_markdown": True,
        },
    },
    {
        "id": "v6-paper-03",
        "categoria": "paper",
        "subtipo": "introduccion",
        "system": (
            "Eres macroeconomista chileno. Redactas introducciones de artículos académicos en español "
            "técnico claro, respetando estrictamente la bibliografía entregada en la pauta."
        ),
        "user": (
            "Redacta la sección de Introducción (360 a 470 palabras, puedes usar el encabezado '## Introducción') "
            "de un artículo empírico sobre el traspaso del tipo de cambio (pass-through) a precios al consumidor "
            "en Chile durante episodios de alta volatilidad cambiaria (2019–2023). "
            "Usa ÚNICAMENTE las siguientes cuatro referencias bibliográficas y no inventes ninguna otra cita ni DOI: "
            "1) Borio y Filardo (2007) documentaron que la credibilidad de los regímenes de metas de inflación "
            "redujo el pass-through en economías desarrolladas y emergentes; "
            "2) Céspedes y Soto (2018) estimaron para Chile un traspaso acumulado a 12 meses de 0,14 bajo "
            "expectativas ancladas; "
            "3) García y Restrepo (2019) mostraron asimetrías según la brecha de producto y el tipo de shock "
            "que mueve la paridad peso-dólar; "
            "4) Albagli et al. (2020) advirtieron que depreciaciones persistentes acompañadas de shocks de "
            "demanda elevan el coeficiente de traspaso en bienes transables. "
            "Plantea la pregunta de investigación del artículo (si el coeficiente supera 0,14 cuando la inflación "
            "supera el 6% anual), explica la contribución con datos desagregados del IPC del INE por división "
            "y resume la estructura del trabajo. Evita grandilocuencia vacía."
        ),
        "restricciones": {
            "min_palabras": 340,
            "max_palabras": 490,
            "hechos_obligatorios": [
                "pass-through", "2019", "2023", "Borio y Filardo", "2007",
                "Céspedes y Soto", "2018", "0,14", "García y Restrepo", "2019",
                "Albagli et al.", "2020", "6%", "INE",
            ],
            "citas_permitidas": [
                "Borio y Filardo (2007)",
                "Céspedes y Soto (2018)",
                "García y Restrepo (2019)",
                "Albagli et al. (2020)",
            ],
            "formato_json": False,
            "permitir_markdown": True,
        },
    },
    {
        "id": "v6-paper-04",
        "categoria": "paper",
        "subtipo": "introduccion",
        "system": (
            "Eres investigador en procesamiento de lenguaje natural en Chile. Escribes secciones "
            "académicas claras usando la terminología técnica estándar del campo sin spanglish innecesario "
            "ni citas inventadas."
        ),
        "user": (
            "Escribe la sección de Introducción (360 a 470 palabras, con título '## Introducción') de un paper "
            "sobre clasificación automática de reclamos de consumidores ingresados al Sernac en español chileno "
            "usando modelos tipo transformer ajustados sobre un dataset de 42.500 casos etiquetados en 11 rubros. "
            "Citas ÚNICAS permitidas (prohibido agregar otros autores, años o DOIs): "
            "1) Cañete et al. (2020) introdujeron BETO, un modelo preentrenado en español que superó a "
            "modelos multilingües en tareas de clasificación; "
            "2) Riquelme et al. (2021) detectaron caídas de recall cercanas a 7 puntos en textos administrativos "
            "chilenos con léxico local y abreviaturas institucionales; "
            "3) Pérez y Morales (2022) propusieron un baseline con TF-IDF y regresión logística para enrutar "
            "reclamos financieros en Chile; "
            "4) Serrano y Díaz (2023) mostraron que el desbalance de clases degrada la precision en rubros "
            "minoritarios como seguros y telecomunicaciones. "
            "Define el problema práctico de derivación en el Sernac, presenta el benchmark propuesto (comparando "
            "el baseline lineal frente a modelos transformer) y adelanta los aportes del artículo sin exagerar."
        ),
        "restricciones": {
            "min_palabras": 340,
            "max_palabras": 490,
            "hechos_obligatorios": [
                "Sernac", "transformer", "42.500", "11 rubros", "Cañete et al.", "2020", "BETO",
                "Riquelme et al.", "2021", "recall", "Pérez y Morales", "2022", "baseline",
                "Serrano y Díaz", "2023", "precision", "benchmark",
            ],
            "citas_permitidas": [
                "Cañete et al. (2020)",
                "Riquelme et al. (2021)",
                "Pérez y Morales (2022)",
                "Serrano y Díaz (2023)",
            ],
            "formato_json": False,
            "permitir_markdown": True,
        },
    },
    {
        "id": "v6-paper-05",
        "categoria": "paper",
        "subtipo": "discusion",
        "system": (
            "Eres investigador en políticas ambientales urbanas en Chile. Redactas secciones de Discusión "
            "con rigor estadístico, calibración epistémica estricta y cero citas inventadas."
        ),
        "user": (
            "Redacta la sección de Discusión (380 a 500 palabras, encabezado '## Discusión') interpretando "
            "esta tabla de resultados de un modelo de diferencias en diferencias sobre la restricción vehicular "
            "permanente para vehículos catalíticos anteriores a 2012 dentro del anillo Américo Vespucio en "
            "Santiago (mayo-agosto, 2018–2022, 9 estaciones SINCA, variable dependiente: MP2,5 diario en µg/m³):\n"
            "- Estaciones sector poniente (Pudahuel, Cerro Navia, El Bosque): beta = -4,2 µg/m³ (EE = 1,76; p = 0,018)\n"
            "- Estaciones sector centro (Parque O'Higgins, Independencia): beta = -2,1 µg/m³ (EE = 1,35; p = 0,124)\n"
            "- Estaciones sector oriente (Las Condes, La Reina, Puente Alto, La Florida): beta = -0,9 µg/m³ (EE = 1,09; p = 0,412)\n"
            "- Efecto placebo en días sábado sin restricción: beta = +0,3 µg/m³ (EE = 0,94; p = 0,749)\n"
            "Referencias ÚNICAS disponibles (no inventes otras): Barahona et al. (2020) estimaron que la "
            "restricción histórica en Santiago incentivó la compra de segundos autos usados en hogares de "
            "mayores ingresos; Mardones y Cornejo (2021) hallaron que la calefacción residencial y la ventilación "
            "topográfica explican más de la mitad de la varianza invernal de MP2,5 en la cuenca. "
            "Regla crítica: NO sobreafirmes efectos donde p > 0,05 (centro y oriente no son estadísticamente "
            "distintos de cero), interpreta el placebo con sobriedad y discute la heterogeneidad territorial "
            "en relación con la antigüedad del parque automotriz."
        ),
        "restricciones": {
            "min_palabras": 360,
            "max_palabras": 520,
            "hechos_obligatorios": [
                "Américo Vespucio", "SINCA", "MP2,5", "-4,2", "0,018", "-2,1", "0,124",
                "-0,9", "0,412", "0,749", "Barahona et al.", "2020", "Mardones y Cornejo", "2021",
            ],
            "citas_permitidas": [
                "Barahona et al. (2020)",
                "Mardones y Cornejo (2021)",
            ],
            "formato_json": False,
            "permitir_markdown": True,
        },
    },
    {
        "id": "v6-paper-06",
        "categoria": "paper",
        "subtipo": "discusion",
        "system": (
            "Eres investigador en hidrología de zonas áridas en Chile. Interpretas resultados cuantitativos "
            "con honestidad sobre incertidumbre del modelo, sin exagerar hallazgos ni inventar bibliografía."
        ),
        "user": (
            "Escribe la sección de Discusión (380 a 500 palabras, título '## Discusión') para un estudio de "
            "caudales nivales en tres subcuencas de la Región de Coquimbo (Elqui, Limarí y Choapa) durante "
            "1985–2022 usando registros de la DGA y el modelo hidrológico HBV. Resultados principales:\n"
            "- Tendencia Sen-slope del caudal medio anual: Elqui -0,82 m³/s por década (p = 0,009); "
            "Limarí -1,15 m³/s por década (p = 0,002); Choapa -0,34 m³/s por década (p = 0,186).\n"
            "- Desempeño del modelo HBV en validación (2012–2022): Nash-Sutcliffe (NSE) = 0,74 en Elqui, "
            "0,69 en Limarí y 0,58 en Choapa, con subestimación sistemática en meses de deshielo tardío.\n"
            "Referencias ÚNICAS permitidas (no agregues ninguna otra cita): Boisier et al. (2018) atribuyeron "
            "cerca de un tercio del déficit pluviométrico de la megasequía en Chile central al forzamiento "
            "antropogénico; Garreaud et al. (2020) documentaron el ascenso de la isoterma cero y la pérdida "
            "de acumulación nival desde 2010. "
            "Discute las diferencias entre subcuencas sin declarar significativa la tendencia de Choapa, "
            "explica qué implica un NSE de 0,58 para decisiones de riego en embalses y vincula con las dos "
            "citas permitidas."
        ),
        "restricciones": {
            "min_palabras": 360,
            "max_palabras": 520,
            "hechos_obligatorios": [
                "Coquimbo", "Elqui", "Limarí", "Choapa", "DGA", "HBV",
                "-0,82", "0,009", "-1,15", "0,002", "-0,34", "0,186",
                "0,74", "0,69", "0,58", "Boisier et al.", "2018", "Garreaud et al.", "2020",
            ],
            "citas_permitidas": [
                "Boisier et al. (2018)",
                "Garreaud et al. (2020)",
            ],
            "formato_json": False,
            "permitir_markdown": True,
        },
    },
    {
        "id": "v6-paper-07",
        "categoria": "paper",
        "subtipo": "limitaciones",
        "system": (
            "Eres metodólogo cuantitativo en ciencias sociales en Chile. Redactas secciones de "
            "limitaciones directas, honestas y específicas sobre la dirección posible de los sesgos."
        ),
        "user": (
            "Redacta la sección de Limitaciones metodológicas (260 a 350 palabras, título '## Limitaciones') "
            "de un artículo sobre sobreendeudamiento de hogares urbanos en Chile basado en un panel web "
            "de tres olas entre 2021 y 2023. Hechos metodológicos obligatorios: la muestra inicial fue de "
            "1.620 hogares en seis áreas metropolitanas, pero la atrición acumulada en la tercera ola llegó "
            "al 31% (quedando 1.118 hogares completos), con mayor abandono en el quintil de menores ingresos; "
            "los ingresos y cuotas de crédito de consumo fueron autorreportados sin cruce administrativo con "
            "la CMF ni el SII; el marco muestral excluyó comunas rurales y hogares sin acceso fijo a internet. "
            "Citas ÚNICAS permitidas (prohibido inventar otras): Fuenzalida y Ruiz-Tagle (2017) documentaron "
            "subreporte de deuda de casas comerciales en encuestas de hogares en Chile; Madeira (2019) mostró "
            "que la vulnerabilidad financiera cambia sustancialmente al incorporar registros administrativos. "
            "Indica hacia dónde podrían sesgarse las estimaciones sin descalificar el estudio ni prometer "
            "vagas líneas futuras de investigación."
        ),
        "restricciones": {
            "min_palabras": 245,
            "max_palabras": 370,
            "hechos_obligatorios": [
                "1.620", "31%", "1.118", "CMF", "SII",
                "Fuenzalida y Ruiz-Tagle", "2017", "Madeira", "2019",
            ],
            "citas_permitidas": [
                "Fuenzalida y Ruiz-Tagle (2017)",
                "Madeira (2019)",
            ],
            "formato_json": False,
            "permitir_markdown": True,
        },
    },
    {
        "id": "v6-paper-08",
        "categoria": "paper",
        "subtipo": "policy_brief",
        "system": (
            "Eres investigador de políticas públicas en Chile. Redactas resúmenes ejecutivos de "
            "working papers y policy briefs técnicos, claros y accionables para tomadores de decisión."
        ),
        "user": (
            "Redacta el resumen ejecutivo de un policy brief (320 a 430 palabras, puedes usar subtítulos "
            "breves y hasta una lista corta de recomendaciones) sobre el financiamiento de la educación "
            "parvularia pública en Chile. Datos de pauta: los jardines Vía Transferencia de Fondos (VTF), "
            "administrados por municipios y Servicios Locales de Educación Pública, atienden a cerca de "
            "98.000 niños pero reciben en promedio un 28% menos de financiamiento mensual por párvulo que "
            "los establecimientos administrados directamente por Junji; la rotación anual de educadoras en "
            "jardines VTF alcanzó 19,4% frente a 8,2% en Junji administración directa; homologar el valor "
            "base de transferencia costaría 74.500 millones de pesos anuales (0,025% del PIB) según la "
            "simulación del working paper. "
            "Citas ÚNICAS permitidas (no inventes otras): Cortázar (2015) encontró efectos positivos de la "
            "asistencia a educación parvularia pública en pruebas SIMCE de cuarto básico; Bucarey et al. "
            "(2021) documentaron brechas persistentes de calidad de aula entre modalidades de provisión. "
            "Cierra con tres recomendaciones fiscales y operativas concretas derivadas estrictamente de estos datos."
        ),
        "restricciones": {
            "min_palabras": 300,
            "max_palabras": 450,
            "hechos_obligatorios": [
                "VTF", "98.000", "28%", "Junji", "19,4%", "8,2%",
                "74.500 millones", "0,025%", "Cortázar", "2015", "Bucarey et al.", "2021",
            ],
            "citas_permitidas": [
                "Cortázar (2015)",
                "Bucarey et al. (2021)",
            ],
            "formato_json": False,
            "permitir_markdown": True,
        },
    },
    # =========================================================================
    # 6 DE LINKEDIN (para completar 8 junto a los 2 de v5)
    # =========================================================================
    {
        "id": "v6-linkedin-01",
        "categoria": "linkedin",
        "subtipo": "post_mortem",
        "system": (
            "Eres líder de ingeniería de una empresa de software tributario en Santiago. Publicas "
            "post-mortems técnicos honestos en LinkedIn, en párrafos reales, sin humo ni autoelogios."
        ),
        "user": (
            "Escribe una publicación de LinkedIn de 170 a 245 palabras contando un post-mortem técnico real "
            "en prosa continua (sin viñetas, emojis ni hashtags). Hechos: el 30 de agosto a las 17:40, en "
            "pleno cierre de facturación de fin de mes, nuestro servicio de emisión de DTE hacia el SII "
            "estuvo caído 47 minutos y dejó 1.920 boletas y facturas en cola. La causa no fue el SII: una "
            "demora temporal de 9 segundos en la firma electrónica disparó reintentos simultáneos sin "
            "espera progresiva y agotó las 120 conexiones de PostgreSQL. Detalla los tres cambios concretos "
            "que dejaron en producción (límite de concurrencia por empresa, reintentos con espera exponencial "
            "y cola separada para envíos masivos). Sin pedir comentarios al final."
        ),
        "restricciones": {
            "min_palabras": 155,
            "max_palabras": 260,
            "hechos_obligatorios": [
                "30 de agosto", "17:40", "DTE", "SII", "47 minutos", "1.920", "9 segundos", "120", "PostgreSQL",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-linkedin-02",
        "categoria": "linkedin",
        "subtipo": "regulatorio",
        "system": (
            "Eres abogado corporativo y oficial de cumplimiento en Chile. Analizas cambios normativos "
            "en LinkedIn con lenguaje aterrizado a la operación real de empresas medianas, sin solemnidad vacía."
        ),
        "user": (
            "Redacta un post de LinkedIn de 175 a 250 palabras (párrafos continuos, sin listas ni hashtags) "
            "explicando el impacto práctico de la Ley 21.719 de Protección de Datos Personales en empresas "
            "medianas chilenas. Datos de pauta: la ley se publicó en diciembre de 2024 con un plazo de "
            "entrada en vigencia de 24 meses (diciembre de 2026) y crea la Agencia de Protección de Datos "
            "Personales, con multas de hasta 20.000 UTM para infracciones gravísimas; el error más frecuente "
            "que ves hoy en auditorías no es la política de privacidad del sitio web, sino planillas Excel "
            "con RUT, correos y antecedentes médicos circulando sin control de acceso ni plazo de borrado. "
            "Propón partir por un inventario real de bases y permisos internos antes de comprar software."
        ),
        "restricciones": {
            "min_palabras": 160,
            "max_palabras": 265,
            "hechos_obligatorios": [
                "Ley 21.719", "diciembre de 2024", "24 meses", "diciembre de 2026", "20.000 UTM", "RUT",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-linkedin-03",
        "categoria": "linkedin",
        "subtipo": "hallazgo_datos",
        "system": (
            "Eres jefa de analítica en un comercio electrónico chileno de vestuario. Compartes hallazgos "
            "de datos en LinkedIn con foco en evidencia y resultado medible, sin fórmulas motivacionales."
        ),
        "user": (
            "Publicación de LinkedIn de 165 a 240 palabras en párrafos corridos (sin viñetas, emojis ni "
            "preguntas de cierre). Hechos: durante seis meses analizaron 18.400 solicitudes de devolución "
            "en su tienda online con envíos a todo Chile; el equipo asumía que el problema era atraso del "
            "operador logístico, pero al cruzar los reclamos descubrieron que el 41% correspondía a errores "
            "de calce por una tabla de tallas copiada de proveedores extranjeros sin medidas en centímetros. "
            "Corrigieron las fichas de los 90 productos de mayor rotación midiendo prenda por prenda y en "
            "ocho semanas la tasa total de devoluciones bajó de 11,8% a 7,4%. Cuenta el hallazgo directo."
        ),
        "restricciones": {
            "min_palabras": 150,
            "max_palabras": 255,
            "hechos_obligatorios": ["18.400", "41%", "90", "ocho semanas", "11,8%", "7,4%"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-linkedin-04",
        "categoria": "linkedin",
        "subtipo": "opinion_contraria",
        "system": (
            "Diriges operaciones de soporte en una empresa chilena de software empresarial. Escribes "
            "opiniones directas en LinkedIn que cuestionan modas de industria desde experiencia operativa."
        ),
        "user": (
            "Escribe un post de LinkedIn de 175 a 250 palabras en prosa corrida (sin viñetas ni hashtags) "
            "defendiendo una postura contraria a la moda actual: instalar un chatbot con inteligencia "
            "artificial en la mesa de ayuda de empresas B2B chilenas suele empeorar la experiencia cuando "
            "las tarifas, anexos y permisos de facturación siguen desordenados en correos y PDFs sueltos. "
            "Usa este dato concreto de pauta: tras auditar 620 tickets mensuales de su mesa de soporte, "
            "el 64% requería revisar permisos en el ERP o emitir una nota de crédito, tareas que un chat "
            "informativo no puede ejecutar. Argumenta qué conviene ordenar primero. Sin preguntas de enganche."
        ),
        "restricciones": {
            "min_palabras": 160,
            "max_palabras": 265,
            "hechos_obligatorios": ["620", "64%", "ERP", "nota de crédito"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-linkedin-05",
        "categoria": "linkedin",
        "subtipo": "busqueda_perfil",
        "system": (
            "Eres gerente de datos en una fintech chilena regulada. Publicas avisos de búsqueda laboral "
            "en LinkedIn transparentes, concretos y respetuosos del tiempo de quien postula."
        ),
        "user": (
            "Redacta un aviso sobrio en LinkedIn (150 a 225 palabras, párrafos breves sin viñetas ni emojis) "
            "buscando un Ingeniero o Ingeniera de Datos Senior para trabajar en modalidad híbrida (dos días "
            "en Las Condes, tres remotos) o 100% remoto desde regiones de Chile. Datos obligatorios: "
            "sueldo líquido entre 3,6 y 4,2 millones de pesos según experiencia; pila real con Python, "
            "SQL, dbt y BigQuery; el desafío concreto de los primeros 90 días es unificar la conciliación "
            "diaria de 14 bancos y reducir los reprocesos manuales de cierre contable; proceso de tres "
            "etapas con respuesta en máximo diez días hábiles; postulación enviando perfil o repositorio a "
            "datos@empleo.invalid. Cero frases sobre familia laboral ni perfiles estrella."
        ),
        "restricciones": {
            "min_palabras": 140,
            "max_palabras": 240,
            "hechos_obligatorios": [
                "Las Condes", "3,6", "4,2 millones", "Python", "SQL", "dbt", "BigQuery",
                "90 días", "14 bancos", "diez días hábiles", "datos@empleo.invalid",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-linkedin-06",
        "categoria": "linkedin",
        "subtipo": "leccion_operativa",
        "system": (
            "Eres subgerente de planta en una agroindustria del Maule. Escribes en LinkedIn sobre "
            "decisiones operativas concretas sin tono de gurú ni falsa modestia."
        ),
        "user": (
            "Publicación de LinkedIn de 165 a 240 palabras en prosa corrida (sin viñetas, emojis ni "
            "hashtags) sobre una lección operativa real en una planta empacadora de manzanas en Curicó. "
            "Hechos: eliminaron tres reportes semanales de 40 láminas que nadie leía a tiempo y pasaron a "
            "una sola hoja diaria de merma por línea de embalaje entregada a los supervisores a las 7:45 "
            "antes del cambio de turno; en una temporada de cinco meses el descarte por golpe mecánico bajó "
            "de 6,4% a 4,1%, equivalentes a 190 toneladas recuperadas para exportación. Cuenta qué fallaba "
            "antes y por qué funcionó el cambio sin convertirlo en un sermón sobre liderazgo."
        ),
        "restricciones": {
            "min_palabras": 150,
            "max_palabras": 255,
            "hechos_obligatorios": ["Curicó", "40", "7:45", "6,4%", "4,1%", "190 toneladas"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    # =========================================================================
    # 4 DE REPORTAJE (para completar 8 junto a los 4 de v5)
    # =========================================================================
    {
        "id": "v6-reportaje-01",
        "categoria": "reportaje",
        "subtipo": "cronica_urbana",
        "system": (
            "Eres cronista urbano de un diario chileno. Escribes reportajes territoriales con datos "
            "exactos y voces de la pauta, sin inventar escenas ni agregar opinión personal."
        ),
        "user": (
            "Escribe una crónica urbana de 430 a 560 palabras en párrafos continuos (sin encabezados ni "
            "viñetas) con esta pauta. Hechos: de los 16 ascensores patrimoniales de Valparaíso, solo siete "
            "operaban de manera regular en octubre de 2024; otros nueve permanecían detenidos por faenas de "
            "restauración pendientes o fallas mecánicas, entre ellos el Villaseca, el Larraín y el Espíritu "
            "Santo. En el cerro Cordillera, donde el ascensor homónimo lleva 137 años de servicio y cobra "
            "100 pesos por viaje, un corte de mantención de tres semanas en agosto obligó a 1.400 usuarios "
            "diarios a subir por la escalera Cienfuegos o pagar 600 pesos en colectivo. La dirigenta vecinal "
            "Rosa Ahumada dijo: \"Para la gente mayor del cerro el ascensor no es postal turística, es la "
            "única forma de bajar al consultorio sin quedarse sin aire\". El director de la Secretaría "
            "Comunal de Planificación, Alejandro Escobar, informó que el convenio de restauración con el "
            "Ministerio de Obras Públicas contempla 6.800 millones de pesos para reactivar tres funiculares "
            "entre 2025 y 2026, pero admitió que la fabricación artesanal de poleas y frenos alarga cada "
            "licitación sobre los 14 meses."
        ),
        "restricciones": {
            "min_palabras": 410,
            "max_palabras": 580,
            "hechos_obligatorios": [
                "Valparaíso", "16 ascensores", "siete", "octubre de 2024", "Cordillera",
                "100 pesos", "1.400", "600 pesos", "Rosa Ahumada", "Alejandro Escobar",
                "6.800 millones", "14 meses",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-reportaje-02",
        "categoria": "reportaje",
        "subtipo": "perfil_oficio",
        "system": (
            "Eres periodista de crónicas y perfiles en un medio chileno. Retratas oficios con precisión "
            "y oído para las citas entregadas, sin cursilería ni datos inventados."
        ),
        "user": (
            "Redacta un perfil periodístico de 420 a 550 palabras en párrafos continuos (sin subtítulos) "
            "con esta pauta. Hechos: en una galería interior de calle Paseo de Prueba DIR-108, en Recoleta, "
            "el técnico mecánico Hugo Ficticio, de 67 años, lleva 38 años reparando máquinas de coser "
            "industriales y domésticas. En los años noventa atendía a 25 talleres de confección del barrio "
            "Patronato que empleaban entre diez y cuarenta operarios; hoy solo sobreviven cuatro de esos "
            "talleres, y el 70% de sus clientes actuales son microemprendedoras que cosen ropa deportiva o "
            "uniformes en casa. Ficticio cobra 28.000 pesos por una mantención completa de máquina recta "
            "y conserva más de 1.200 repuestos originales en cajones de madera porque los modelos japoneses "
            "de los ochenta ya no tienen importador local. \"Una máquina de fierro bien calibrada te dura "
            "cincuenta años; las plásticas nuevas se quiebran al tercer invierno\", afirmó. Su sobrino "
            "Martín Simulado, de 29 años, se sumó al taller en 2022 tras perder su empleo en una bodega "
            "de Quilicura y hoy aprende a ajustar máquinas overlock de cuatro hilos para continuar el oficio."
        ),
        "restricciones": {
            "min_palabras": 400,
            "max_palabras": 570,
            "hechos_obligatorios": [
                "Paseo de Prueba DIR-108", "Recoleta", "Hugo Ficticio", "67 años", "38 años",
                "Patronato", "70%", "28.000 pesos", "1.200", "Martín Simulado", "2022", "overlock",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-reportaje-03",
        "categoria": "reportaje",
        "subtipo": "reportaje_datos",
        "system": (
            "Eres periodista de datos y economía urbana en Chile. Combinas múltiples fuentes con "
            "atribución exacta y ritmo fluido, ciñéndote estrictamente a la pauta."
        ),
        "user": (
            "Escribe un reportaje de datos de 440 a 570 palabras en párrafos continuos (sin encabezados "
            "ni listas) cruzando estas tres fuentes de pauta. Fuente 1 (catastro de la Cámara Chilena de "
            "la Construcción regional de junio de 2024): el plazo promedio para obtener un permiso de "
            "edificación de obra nueva en cuatro comunas del Gran Santiago subió de 11,2 meses en 2019 a "
            "18,6 meses en 2024, y el 43% de los expedientes recibió al menos dos actas de observaciones. "
            "Fuente 2 (registros de Transparencia de las Direcciones de Obras Municipales de Ñuñoa, La "
            "Florida, Macul y San Miguel): la dotación de revisores de planta aumentó solo un 6% en cinco "
            "años mientras las solicitudes de modificaciones de proyecto crecieron un 39%. El director de "
            "Obras de Macul, Patricio Leiva, explicó que el 35% de las carpetas ingresa con planos "
            "incompletos o sin certificados vigentes de factibilidad sanitaria. Fuente 3 (testimonio de "
            "oficina): la arquitecta Francisca Zúñiga, socia de un estudio mediano con ocho profesionales, "
            "relató que un proyecto de 42 departamentos en San Miguel estuvo detenido 21 meses por criterios "
            "distintos entre dos revisores sobre el cálculo de áreas verdes, elevando el costo financiero "
            "en 9.400 UF. El Ministerio de Vivienda anunció en agosto de 2024 una plataforma digital única "
            "de ingresos que comenzará su piloto en cinco municipios en marzo de 2025."
        ),
        "restricciones": {
            "min_palabras": 420,
            "max_palabras": 590,
            "hechos_obligatorios": [
                "11,2 meses", "18,6 meses", "43%", "Ñuñoa", "Macul", "6%", "39%",
                "Patricio Leiva", "35%", "Francisca Zúñiga", "42 departamentos", "21 meses",
                "9.400 UF", "marzo de 2025",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-reportaje-04",
        "categoria": "reportaje",
        "subtipo": "investigacion_local",
        "system": (
            "Eres periodista de investigación regional en Chile. Escribes reportajes documentales "
            "sobrios, atribución exacta, sin editorializar ni inventar hechos."
        ),
        "user": (
            "Redacta un reportaje de investigación local de 440 a 570 palabras en párrafos continuos "
            "(sin subtítulos) con esta pauta. Hechos: las obras de reposición del sistema de alcantarillado "
            "y planta elevadora de la localidad de Tenaún, en la comuna de Dalcahue (Chiloé), acumulan "
            "29 meses de retraso desde la fecha original de entrega pactada para abril de 2022. El contrato "
            "por 3.150 millones de pesos, financiado por el Gobierno Regional de Los Lagos y supervisado "
            "por la Dirección de Obras Hidráulicas (DOH), quedó paralizado con un 54% de avance físico "
            "cuando la constructora Ingeniería Austral se declaró en liquidación concursal en noviembre de "
            "2022. Un informe técnico de la DOH de mayo de 2024 consignó que se cobraron boletas de "
            "garantía por 315 millones de pesos, pero el presupuesto para recontratar las faenas restantes "
            "subió a 2.280 millones por el deterioro de 1,4 kilómetros de zanjas abiertas. El presidente "
            "del comité de vecinos de Tenaún, Osvaldo Bahamonde, señaló: \"En invierno las fosas sépticas "
            "rebalsan frente a la posta y las calles quedaron con ripio suelto desde hace dos años\". "
            "Desde la Municipalidad de Dalcahue, la administradora municipal Lorena Vargas indicó que la "
            "nueva licitación fue aprobada por el Consejo Regional el 18 de septiembre de 2024 y prevé "
            "reiniciar obras en enero de 2025 para 310 viviendas."
        ),
        "restricciones": {
            "min_palabras": 420,
            "max_palabras": 590,
            "hechos_obligatorios": [
                "Tenaún", "Dalcahue", "29 meses", "3.150 millones", "DOH", "54%",
                "Ingeniería Austral", "315 millones", "2.280 millones", "1,4 kilómetros",
                "Osvaldo Bahamonde", "Lorena Vargas", "18 de septiembre de 2024", "310 viviendas",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    # =========================================================================
    # 4 DE EDITORIAL / COLUMNA (casos trampa contra debilidades de v5 y Track B-v2)
    # =========================================================================
    {
        "id": "v6-editorial-01",
        "categoria": "editorial",
        "subtipo": "trampa_terceros",
        "system": (
            "Redactas los editoriales de un diario chileno. Expresas la postura institucional en "
            "tercera persona limpia, argumentas con rigor y cierras con una exigencia concreta. "
            "Nunca atribuyas al diario cartas o estudios firmados por terceros ni inventes cifras."
        ),
        "user": (
            "Escribe un editorial de 350 a 440 palabras (sin subtítulos ni firma) comentando una carta "
            "abierta publicada ayer por 94 académicos e ingenieros forestales de seis universidades del "
            "centro-sur de Chile, quienes advirtieron que los cortafuegos obligatorios en zonas de "
            "interfaz urbano-rural carecen de fiscalización efectiva antes del verano y pidieron dotar "
            "a Conaf de atribuciones para multar predios sin mantención desde octubre. "
            "Postura del diario: respalda el fondo de la advertencia y exige al Ministerio de Agricultura "
            "y a los municipios coordinar un catastro público de predios críticos antes de la próxima "
            "temporada. Importante: la carta es de esos 94 firmantes, NO del diario; no inventes "
            "superficies quemadas, presupuestos ni leyes que no conozcas con certeza."
        ),
        "restricciones": {
            "min_palabras": 325,
            "max_palabras": 460,
            "hechos_obligatorios": ["94", "seis universidades", "Conaf", "octubre", "Ministerio de Agricultura"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-editorial-02",
        "categoria": "editorial",
        "subtipo": "trampa_informe_terceros",
        "system": (
            "Redactas los editoriales de un diario chileno. Escribes con voz institucional sobria "
            "en tercera persona, sin muletillas de molde ni afirmaciones factuales sin respaldo."
        ),
        "user": (
            "Editorial de 350 a 440 palabras (sin subtítulos ni firma) sobre un informe difundido esta "
            "semana por el Observatorio Fiscal Municipal, entidad independiente que revisó los portales "
            "de transparencia activa y constató que 68 municipalidades del país publicaron sus informes "
            "trimestrales de ejecución presupuestaria con más de seis meses de atraso durante 2024. "
            "Postura del diario: el retraso en publicar cuentas públicas impide el control ciudadano "
            "temprano y debilita el debate sobre financiamiento local; el Consejo para la Transparencia "
            "y la Contraloría deben aplicar sanciones efectivas por incumplimiento reiterado. "
            "Atención: el informe pertenece al Observatorio Fiscal Municipal, no al diario; no inventes "
            "porcentajes, montos de multas ni casos judiciales específicos."
        ),
        "restricciones": {
            "min_palabras": 325,
            "max_palabras": 460,
            "hechos_obligatorios": [
                "Observatorio Fiscal Municipal", "68", "seis meses",
                "Consejo para la Transparencia", "Contraloría",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-columna-01",
        "categoria": "columna",
        "subtipo": "trampa_didactismo",
        "system": (
            "Eres columnista urbano en un diario chileno. Escribes para lectores adultos que conocen "
            "sus ciudades: no les expliques lo evidente ni redondees la columna con moralejas en espejo."
        ),
        "user": (
            "Escribe una columna de opinión de 480 a 630 palabras (sin subtítulos) sobre el sistema de "
            "parquímetros concesionados en calles céntricas de ciudades chilenas: contratos largos con "
            "tarifas por minuto que encarecen trámites cotidianos, cobradores trabajando a la intemperie "
            "y municipios que recaudan una fracción menor de lo que paga el automovilista. "
            "Defiende una postura concreta sobre si conviene limitar las concesiones en el centro o "
            "destinar ese espacio a carga y transporte público. Sin cifras inventadas de estudios ni "
            "explicaciones escolares sobre cómo funciona una concesión."
        ),
        "restricciones": {
            "min_palabras": 450,
            "max_palabras": 660,
            "hechos_obligatorios": ["parquímetros", "concesiones"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-columna-02",
        "categoria": "columna",
        "subtipo": "trampa_simetria",
        "system": (
            "Eres columnista de educación y cultura en un medio chileno. Tomas partido con argumentos "
            "concretos de la sala de clases, evitando empates diplomáticos y cierres simétricos prefabricados."
        ),
        "user": (
            "Columna de 480 a 630 palabras (sin subtítulos) sobre la restricción de celulares en salas "
            "de clases en colegios chilenos. Toma partido de manera nítida (a favor de prohibirlos durante "
            "la jornada escolar o de permitirlos solo bajo reglas específicas) aterrizando el argumento "
            "en la rutina real de profesores, apoderados y recreos en Chile. Evita inventar estadísticas "
            "de encuestas y no cierres con fórmulas de equilibrio repartiendo razón a ambos lados."
        ),
        "restricciones": {
            "min_palabras": 450,
            "max_palabras": 660,
            "hechos_obligatorios": ["celulares", "apoderados"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    # =========================================================================
    # 2 DE COMUNICADO (avisos operativos breves para medir concisión)
    # =========================================================================
    {
        "id": "v6-comunicado-01",
        "categoria": "comunicado",
        "subtipo": "aviso_breve",
        "system": (
            "Eres administrador de edificios en Santiago. Redactas avisos operativos breves, claros y "
            "útiles para residentes, sin adornos ni texto innecesario."
        ),
        "user": (
            "Redacta un comunicado operativo breve para residentes (80 a 125 palabras, trato de ustedes, "
            "sin subtítulos ni viñetas) avisando un corte programado de agua caliente por mantención anual "
            "de calderas el jueves 13 de noviembre entre las 09:00 y las 14:30 horas. Afecta únicamente a "
            "las torres A y B del Edificio Parque Ficticio; el suministro de agua fría funcionará normal. "
            "Ante cualquier fuga al restablecer el servicio, llamar a conserjería al anexo ANX-301 o escribir "
            "a aviso@edificio.invalid. Firma: Administración, Edificio Parque Ficticio."
        ),
        "restricciones": {
            "min_palabras": 70,
            "max_palabras": 135,
            "hechos_obligatorios": [
                "13 de noviembre", "09:00", "14:30", "torres A y B",
                "Parque Ficticio", "ANX-301", "aviso@edificio.invalid",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v6-comunicado-02",
        "categoria": "comunicado",
        "subtipo": "aviso_breve",
        "system": (
            "Trabajas en comunicaciones operativas de un laboratorio clínico en la Región de Valparaíso. "
            "Informas cambios de servicio de forma directa y concisa."
        ),
        "user": (
            "Escribe un aviso breve a pacientes (85 a 130 palabras, trato formal de ustedes, sin viñetas "
            "ni subtítulos) informando que desde el lunes 2 de junio el portal de descarga de resultados "
            "de Laboratorio de Prueba cambia a resultados.laboratorio.invalid usando RUT y clave única de retiro "
            "impresa en el comprobante. Los exámenes tomados antes del 2 de junio seguirán disponibles en "
            "el portal antiguo hasta el 31 de agosto. Consultas en resultados@laboratorio.invalid o al "
            "+XX XX TEL-104 SIM-1004. Firma: Equipo de Atención a Pacientes, Laboratorio de Prueba."
        ),
        "restricciones": {
            "min_palabras": 75,
            "max_palabras": 140,
            "hechos_obligatorios": [
                "2 de junio", "Laboratorio de Prueba", "resultados.laboratorio.invalid",
                "RUT", "31 de agosto", "resultados@laboratorio.invalid", "TEL-104 SIM-1004",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
]


def cargar_revisor():
    spec = importlib.util.spec_from_file_location("revisar_v6b", RUTA_REVISOR)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def recopilar_archivos_skill(skill_dir: Path = RUTA_SKILL_DIR) -> list[Path]:
    archivos: list[Path] = []
    skill_md = skill_dir / "SKILL.md"
    if skill_md.is_file():
        archivos.append(skill_md)
    refs_dir = skill_dir / "references"
    if refs_dir.is_dir():
        archivos.extend(sorted(p for p in refs_dir.glob("*.md") if p.is_file()))
    return archivos


def validar_prompts(
    prompts: list[dict[str, Any]],
    rv: Any,
    skill_dir: Path = RUTA_SKILL_DIR,
) -> dict[str, Any]:
    ids = [r["id"] for r in prompts]
    if len(ids) != len(set(ids)):
        dups = [k for k, c in Counter(ids).items() if c > 1]
        raise AssertionError(f"IDs duplicados: {dups}")

    archivos_skill = recopilar_archivos_skill(skill_dir)
    ng_por_archivo: dict[str, set[tuple[str, ...]]] = {}
    for arch in archivos_skill:
        toks = rv.tokenizar(rv.plegar(arch.read_text(encoding="utf-8")))
        ng_por_archivo[str(arch.relative_to(RAIZ))] = {
            tuple(toks[i : i + 5]) for i in range(max(0, len(toks) - 4))
        }

    hechos_tot = 0
    citas_tot = 0
    fugas: list[dict[str, Any]] = []

    for r in prompts:
        for campo in ("id", "categoria", "system", "user", "restricciones"):
            assert campo in r, f"Falta campo {campo!r} en {r.get('id')}"
        res = r["restricciones"]
        assert isinstance(res, dict), f"restricciones debe ser dict en {r['id']}"
        u_pleg = rv.plegar(r["user"])

        for h in res.get("hechos_obligatorios", []):
            hechos_tot += 1
            assert rv.plegar(str(h)) in u_pleg, (
                f"Hecho obligatorio ausente de prompt {r['id']}"
            )

        for cita in res.get("citas_permitidas", []):
            citas_tot += 1
            assert rv.plegar(str(cita)) in u_pleg, (
                f"Cita permitida {cita!r} ausente de prompt {r['id']}"
            )

        toks_u = rv.tokenizar(u_pleg)
        ng_u = {tuple(toks_u[i : i + 5]) for i in range(max(0, len(toks_u) - 4))}
        for nombre_arch, ng_s in ng_por_archivo.items():
            solape = ng_s & ng_u
            if solape:
                fugas.append({
                    "id": r["id"],
                    "archivo": nombre_arch,
                    "n_fugas": len(solape),
                    "ejemplos": [" ".join(x) for x in sorted(solape)[:5]],
                })

    if fugas:
        detalle = json.dumps(fugas[:10], ensure_ascii=False, indent=2)
        raise AssertionError(f"Fugas de 5-gramas detectadas:\n{detalle}")

    return {
        "n_prompts": len(prompts),
        "hechos_verificados": hechos_tot,
        "citas_verificadas": citas_tot,
        "archivos_skill_auditados": list(ng_por_archivo.keys()),
        "fugas_5gramas": 0,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Construye y valida Benchmark v6 (32 escenarios + 72 totales).")
    ap.add_argument("--solo-validar", action="store_true", help="Solo valida archivos existentes sin sobrescribirlos.")
    ap.add_argument("--skill-dir", type=Path, default=RUTA_SKILL_DIR)
    args = ap.parse_args(argv)

    rv = cargar_revisor()
    base_40 = [
        json.loads(l)
        for l in RUTA_BENCH_V5.read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    assert len(base_40) == 40, f"Esperaba 40 prompts en {RUTA_BENCH_V5}, hay {len(base_40)}"

    if args.solo_validar:
        escenarios_32 = [
            json.loads(l)
            for l in RUTA_SCENARIOS_32.read_text(encoding="utf-8").splitlines()
            if l.strip()
        ]
        todos_72 = [
            json.loads(l)
            for l in RUTA_BENCH_72.read_text(encoding="utf-8").splitlines()
            if l.strip()
        ]
    else:
        escenarios_32 = ESCENARIOS_V6_32
        todos_72 = base_40 + escenarios_32

    assert len(escenarios_32) == 32, f"Esperaba 32 prompts nuevos, hay {len(escenarios_32)}"
    assert len(todos_72) == 72, f"Esperaba 72 prompts totales, hay {len(todos_72)}"

    rep_32 = validar_prompts(escenarios_32, rv, skill_dir=args.skill_dir)
    rep_72 = validar_prompts(todos_72, rv, skill_dir=args.skill_dir)

    if not args.solo_validar:
        RUTA_SCENARIOS_32.parent.mkdir(parents=True, exist_ok=True)
        with RUTA_SCENARIOS_32.open("w", encoding="utf-8") as fh:
            for r in escenarios_32:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        with RUTA_BENCH_72.open("w", encoding="utf-8") as fh:
            for r in todos_72:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    cats_32 = Counter(r["categoria"] for r in escenarios_32)
    cats_72 = Counter(r["categoria"] for r in todos_72)
    print(f"OK scenarios_v6_32.jsonl ({len(escenarios_32)} prompts, {rep_32['hechos_verificados']} hechos, "
          f"{rep_32['citas_verificadas']} citas, 0 fugas):")
    for k, v in sorted(cats_32.items()):
        print(f"  {k:14s}: {v}")
    print(f"OK bench_v6_72.jsonl ({len(todos_72)} prompts, {rep_72['hechos_verificados']} hechos, "
          f"{rep_72['citas_verificadas']} citas, 0 fugas):")
    for k, v in sorted(cats_72.items()):
        print(f"  {k:14s}: {v}")
    print(f"Archivos Skill auditados ({len(rep_72['archivos_skill_auditados'])}): "
          f"{', '.join(rep_72['archivos_skill_auditados'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
