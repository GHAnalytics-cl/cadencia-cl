#!/usr/bin/env python3
"""Construye y valida el benchmark estratificado v5 (40 prompts · 11 géneros chilenos).

Incluye los 24 prompts del núcleo histórico (`torneo_24.jsonl`) para trazabilidad directa
contra v4, más 16 prompts nuevos que cierran los vacíos detectados en v4:
- 4 reportajes/crónicas con pauta rica multi-fuente (género nuevo en torneo)
- 4 reescrituras de textos reales con AI-slop, anglicismos, registro peninsular y jerga burocrática
- 2 noticias de pauta rica multi-fuente (sin forzar relleno tautológico)
- 2 columnas exigentes (ironía cultural/urbana + voz sobria anti-plantilla)
- 2 encargos de formato JSON estricto multi-campo con conteo exacto
- 1 minuta en prosa corrida sin subtítulos ni viñetas + 1 comunicado de crisis de facturación

Uso::

    uv run python scripts/construir_bench_v5.py
"""

from __future__ import annotations

import importlib.util
import json
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
RUTA_TORNEO_24 = RAIZ / "datos/eval/skill/torneo_24.jsonl"
RUTA_SALIDA = RAIZ / "datos/eval/skill/bench_v5_40.jsonl"
RUTA_SKILL = RAIZ / "skills/escritura-chilena-humana/SKILL.md"
RUTA_REVISOR = RAIZ / "skills/escritura-chilena-humana/scripts/revisar.py"

NUEVOS_16 = [
    # --- 4 Reportajes / Crónicas (género nuevo, pauta rica multi-fuente) ---
    {
        "id": "v5-reportaje-01",
        "categoria": "reportaje",
        "system": (
            "Eres periodista de investigación de un medio chileno. Escribes reportajes con precisión documental, "
            "atribución seca, ritmo variado y cero opinión personal. Usas exclusivamente los hechos y citas de la pauta."
        ),
        "user": (
            "Escribe un reportaje breve de 440 a 580 palabras en párrafos continuos, sin intertítulos ni listas, con esta pauta. "
            "Hechos: entre enero de 2021 y octubre de 2023, la Municipalidad de San Pedro de la Paz adjudicó seis tratos "
            "directos consecutivos por 1.840 millones de pesos a la empresa Servicios Ambientales del Biobío para el retiro "
            "de residuos domiciliarios, invocando urgencia tras el término del contrato anterior en diciembre de 2020. "
            "Un informe de la Contraloría Regional del Biobío, fechado el 14 de noviembre de 2023, objetó que el municipio "
            "tardó 34 meses en publicar las bases de una nueva licitación pública y pagó un 19% más por tonelada retirada "
            "que el promedio de las comunas vecinas del Gran Concepción. La concejala Pamela Morales dijo: \"Cada cuatro meses "
            "nos traían el mismo decreto de emergencia el día antes de que venciera el servicio, sin dejarnos alternativa\". "
            "Desde la administración municipal, el director jurídico Esteban Herrera explicó que el retraso se debió a dos "
            "impugnaciones de oferentes ante el Tribunal de Contratación Pública en 2022 y aseguró que la licitación definitiva "
            "se adjudicará en marzo de 2024. La Contraloría dio 30 días hábiles al municipio para iniciar un sumario interno y "
            "remitir el cronograma de licitación."
        ),
        "restricciones": {
            "min_palabras": 420,
            "max_palabras": 600,
            "hechos_obligatorios": [
                "San Pedro de la Paz", "1.840 millones", "Servicios Ambientales del Biobío",
                "14 de noviembre de 2023", "34 meses", "19%", "Pamela Morales",
                "Esteban Herrera", "marzo de 2024", "30 días hábiles",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v5-reportaje-02",
        "categoria": "reportaje",
        "system": (
            "Eres cronista de un medio digital chileno. Escribes reportajes territoriales claros, sobrios y pegados a las "
            "voces y cifras de la pauta, sin inventar escenas ni datos externos."
        ),
        "user": (
            "Redacta una crónica de 420 a 560 palabras en prosa corrida (sin subtítulos) con esta pauta. "
            "Hechos: en la caleta La Boca de Navidad, región de O'Higgins, 58 recolectores de orilla registrados en el "
            "sindicato local llevan cinco temporadas registrando una caída en la extracción de cochayuyo y luche. "
            "Según el registro del sindicato, entre 2018 y 2023 el volumen seco entregado bajó de 112 toneladas anuales a 67 "
            "toneladas, mientras el precio pagado por los intermediarios se mantuvo en 1.900 pesos el kilo de cochayuyo seco. "
            "El presidente del sindicato, Héctor Jara, atribuyó la merma al aumento de marejadas en invierno y al cierre de "
            "dos caminos privados hacia los roqueríos del sector sur. \"Antes bajábamos en camioneta hasta la playa; hoy hay "
            "que cargar los sacos casi un kilómetro por el barranco\", dijo Jara. La bióloga marina Claudia Retamal, del "
            "Centro de Estudios Costeros de Valparaíso, indicó que en los últimos seis años la temperatura superficial del mar "
            "en la zona subió 0,8 grados y recomendó establecer vedas rotativas de tres meses por sector. En octubre de 2023, "
            "el sindicato ingresó una solicitud al Ministerio de Bienes Nacionales para garantizar un acceso peatonal público "
            "en el sector de Las Brisas, trámite que sigue pendiente de resolución."
        ),
        "restricciones": {
            "min_palabras": 400,
            "max_palabras": 580,
            "hechos_obligatorios": [
                "Navidad", "58 recolectores", "112 toneladas", "67", "1.900 pesos",
                "Héctor Jara", "Claudia Retamal", "0,8 grados", "Bienes Nacionales", "Las Brisas",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v5-reportaje-03",
        "categoria": "reportaje",
        "system": (
            "Eres periodista económico y urbano de un diario chileno. Cuentas procesos concretos con citas textuales y cifras "
            "exactas de la pauta, sin adornos ni invenciones."
        ),
        "user": (
            "Escribe un reportaje breve de 400 a 540 palabras (prosa corrida, sin subtítulos) con estos datos. "
            "Hechos: entre 2019 y fines de 2023 cerraron siete librerías independientes y 14 locales tradicionales de las "
            "galerías comerciales del centro de Concepción, entre ellas las galerías Alessandri y Universidad, según un "
            "catastro de la Cámara de Comercio de Concepción publicado en diciembre de 2023. El gremio registró que los "
            "arriendos en esas galerías subieron en promedio de 18 a 27 UF mensuales en cuatro años, mientras el flujo "
            "peatonal en horario vespertino cayó un 31% respecto de 2019. La dueña de Librería del Sur, Isabel Mendoza, "
            "cerró su local de 35 metros cuadrados en septiembre de 2023 tras 22 años de funcionamiento y pasó a vender "
            "solo por despacho a domicilio. \"Con 26 UF de arriendo más gastos comunes tenía que vender cuatro libros por "
            "hora solo para abrir la cortina\", señaló Mendoza. El presidente de la Cámara de Comercio local, Raúl Fuentes, "
            "explicó que la salida de oficinas públicas y el cierre temprano del comercio después de las 19:00 redujeron las "
            "compras de paso, y agregó que pidieron al municipio iluminación nueva y horarios extendidos de parquímetros en "
            "cuatro cuadras de calle Barros Arana."
        ),
        "restricciones": {
            "min_palabras": 380,
            "max_palabras": 560,
            "hechos_obligatorios": [
                "Concepción", "siete librerías", "14 locales", "Alessandri", "18", "27 UF",
                "31%", "Isabel Mendoza", "22 años", "Raúl Fuentes", "19:00", "Barros Arana",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v5-reportaje-04",
        "categoria": "reportaje",
        "system": (
            "Eres reportero de un diario regional del sur de Chile. Escribes crónicas de servicio público precisas, "
            "atribuidas y sin relleno."
        ),
        "user": (
            "Crónica periodística de 380 a 520 palabras en prosa corrida (sin subtítulos) con esta pauta. "
            "Hechos: el servicio ferroviario entre Temuco y Pitrufquén, operado por EFE Sur, transportó 418 mil pasajeros "
            "entre enero y noviembre de 2023, un 26% más que en el mismo período de 2022. El trayecto de 30 kilómetros "
            "tarda 38 minutos y cuesta 1.150 pesos en tarifa general y 380 pesos para estudiantes y adultos mayores. "
            "Sin embargo, los usuarios reclaman que entre las 7:00 y las 8:30 salen solo dos trenes hacia Temuco y que en "
            "días de lluvia los vagones parten completos desde la estación inicial. La técnico en enfermería Marisol "
            "Calfuqueo, que viaja a diario al Hospital Hernán Henríquez Aravena, contó: \"Si pierdo el tren de las 7:15, "
            "el bus en la Ruta 5 me puede demorar más de una hora por el taco en Padre Las Casas\". El gerente zonal de "
            "EFE Sur, Gonzalo Paredes, indicó que la compañía evalúa sumar una tercera frecuencia matinal en el segundo "
            "semestre de 2024, sujeta a la llegada de dos automotores nuevos y a la habilitación de un desvío en Freire "
            "que costará 2.400 millones de pesos."
        ),
        "restricciones": {
            "min_palabras": 360,
            "max_palabras": 540,
            "hechos_obligatorios": [
                "Temuco", "Pitrufquén", "EFE Sur", "418 mil", "26%", "38 minutos",
                "1.150 pesos", "380 pesos", "Marisol Calfuqueo", "Gonzalo Paredes",
                "Freire", "2.400 millones",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    # --- 4 Reescrituras (género clave ausente en torneo_24) ---
    {
        "id": "v5-reescritura-01",
        "categoria": "reescritura",
        "system": (
            "Eres editor de un diario chileno. Reescribes borradores ajenos para quitar clichés, relleno y tono de IA "
            "sin alterar hechos, cifras ni postura del autor. Entrega solo el texto reescrito."
        ),
        "user": (
            "Reescribe este borrador de columna en español chileno limpio y directo, entre 210 y 290 palabras, sin subtítulos "
            "ni viñetas. Conserva todos los datos y la postura del autor sin inventar cifras ni nombres nuevos.\n\n"
            "Borrador:\n"
            "En el dinámico panorama urbano actual, la situación del comercio nocturno en el centro de Santiago "
            "juega un papel crucial en la vida urbana. No es solo un problema de horarios, sino un reflejo de la falta de "
            "articulación institucional. Cabe destacar que decenas de cafés y restaurantes que antes cerraban a las 23:00 "
            "hoy bajan sus cortinas a las 19:30, generando así calles vacías desde temprano y evidenciando una espiral "
            "negativa difícil de revertir. Es importante señalar que el cierre del Metro a las 23:00 y la escasa iluminación "
            "en paseos como Ahumada y Huérfanos desincentivan a los clientes y encarecen el regreso a casa de los "
            "trabajadores. Por un lado, los locatarios piden más patrullaje policial; por otro, los vecinos reclaman por "
            "ruidos molestos. En este sentido, resulta fundamental implementar un enfoque integral que permita recuperar "
            "la vitalidad nocturna. La municipalidad debe coordinar horarios de recolección de basura, reparar focos "
            "dañados y autorizar terrazas con reglas claras de cierre en zonas comerciales. Solo así podremos construir "
            "un centro más vibrante y seguro para todos."
        ),
        "restricciones": {
            "min_palabras": 195,
            "max_palabras": 305,
            "hechos_obligatorios": ["Santiago", "23:00", "19:30", "Metro", "Ahumada", "Huérfanos"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v5-reescritura-02",
        "categoria": "reescritura",
        "system": (
            "Eres editor de comunicaciones internas en Chile. Reescribes textos corporativos llenos de anglicismos y "
            "jerga de consultora a un comunicado claro, uniforme y útil. Conserva todos los datos exactos."
        ),
        "user": (
            "Reescribe este borrador como un comunicado claro y sobrio de 130 a 200 palabras en español de Chile, "
            "con trato consistente (usted o ustedes) y sin anglicismos ni relleno. Conserva todas las fechas, horarios, "
            "lugares y la firma.\n\n"
            "Borrador:\n"
            "Estimado paciente:\n"
            "En aras de potenciar la experiencia y optimizar el workflow de nuestra red, queremos entregarte un update "
            "relevante sobre la atención en Clínica Simulada de Antofagasta. A partir del lunes 11 de noviembre, el módulo "
            "de toma de muestras de calle Imaginaria DIR-106 abrirá a las 7:00 y cerrará a las 13:30 de lunes a sábado. Si necesitas "
            "hacer un examen en ayunas, recuerda traer tu orden médica impresa o en PDF y llegar con 15 minutos de "
            "anticipación. Para tus consultas o feedback, nuestro equipo atenderá en ayuda@clinica.invalid o al teléfono "
            "+XX XX TEL-102 SIM-1002. Esperamos que este robusto cambio mejore significativamente tu experiencia. "
            "Firma: Dirección de Operaciones, Clínica Simulada."
        ),
        "restricciones": {
            "min_palabras": 120,
            "max_palabras": 210,
            "hechos_obligatorios": [
                "Clínica Simulada", "Antofagasta", "11 de noviembre", "Imaginaria DIR-106",
                "7:00", "13:30", "PDF", "15 minutos", "ayuda@clinica.invalid", "TEL-102 SIM-1002",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v5-reescritura-03",
        "categoria": "reescritura",
        "system": (
            "Eres editor de mesa en un diario chileno. Adaptas textos con léxico de España o doblaje neutro al "
            "español periodístico de Chile sin perder ni agregar un solo dato."
        ),
        "user": (
            "Reescribe esta nota en español periodístico de Chile (170 a 250 palabras, prosa corrida, sin subtítulos). "
            "Corrige el registro foráneo y el tono burocrático, y conserva todos los datos y citas exactos.\n\n"
            "Borrador:\n"
            "El Ministerio de Agricultura anunció en Quillota un bono de emergencia de 950 mil pesos para 140 pequeños "
            "productores de aguacate y cítricos afectados por las heladas del 18 y 19 de julio. Según se informó tras las "
            "revisaciones en terreno realizadas por funcionarios de Indap, el daño alcanzó a 310 hectáreas en el valle "
            "del Aconcagua. Los agricultores podrán aplicar al beneficio desde su ordenador o móvil en la web de Indap "
            "hasta el 14 de agosto, o acercarse en autobús a la oficina de calle Inventada DIR-107 entre las 8:30 y las 14:00. "
            "El director regional de Indap, Julián Simulado, manifestó: \"Os informamos que el pago comenzará el 25 de "
            "agosto directo en CuentaRUT o cuenta bancaria\". Asimismo, cabe destacar que quienes arrienden predios "
            "deberán adjuntar su contrato de alquiler vigente."
        ),
        "restricciones": {
            "min_palabras": 160,
            "max_palabras": 265,
            "hechos_obligatorios": [
                "Quillota", "950 mil pesos", "140", "18", "19 de julio", "Indap",
                "310 hectáreas", "Aconcagua", "14 de agosto", "Inventada DIR-107",
                "8:30", "14:00", "Julián Simulado", "25 de agosto", "CuentaRUT",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v5-reescritura-04",
        "categoria": "reescritura",
        "system": (
            "Eres editor de comunicación ejecutiva en Chile. Transformas correos inflados en mensajes claros, breves "
            "y accionables sin inventar ni omitir información."
        ),
        "user": (
            "Reescribe este correo interno de trabajo en español chileno directo y sobrio (95 a 155 palabras). "
            "Mantén todos los montos, fechas, destinatario y firma.\n\n"
            "Borrador:\n"
            "Estimado Rodrigo:\n"
            "En el marco de nuestro constante compromiso con la optimización operativa de la planta de Puerto Montt, "
            "resulta fundamental poner en tu conocimiento una situación relevante que impacta nuestra planificación. "
            "Debido al alza del flete marítimo y al recambio urgente de dos compresores de frío que fallaron el 2 de mayo, "
            "el presupuesto de mantención del segundo trimestre presenta una desviación de 28 millones de pesos sobre los "
            "110 millones aprobados inicialmente. En este contexto, solicito respetuosamente tu validación para reasignar "
            "esos 28 millones desde el fondo de contingencia antes del viernes 16 de mayo a las 12:00, con el objeto de "
            "no retrasar la compra de repuestos con FríoAustral. Quedo a tu entera disposición para navegar juntos "
            "cualquier inquietud. Sin otro particular, saluda atentamente, Carla Gómez, Jefa de Planta."
        ),
        "restricciones": {
            "min_palabras": 85,
            "max_palabras": 165,
            "hechos_obligatorios": [
                "Rodrigo", "Puerto Montt", "2 de mayo", "28 millones", "110 millones",
                "16 de mayo", "12:00", "FríoAustral", "Carla Gómez",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    # --- 2 Noticias de pauta rica multi-fuente ---
    {
        "id": "v5-noticia-01",
        "categoria": "noticia",
        "system": (
            "Eres periodista de la sección Nacional de un diario chileno. Escribes noticias sobrias con atribución "
            "precisa, párrafos cortos y cero opinión. Usa solo la información entregada."
        ),
        "user": (
            "Redacta una noticia de 280 a 380 palabras en prosa corrida (sin subtítulos) con esta pauta. "
            "Hechos: el Primer Tribunal Ambiental de Antofagasta acogió el jueves 22 de agosto una reclamación de la "
            "Junta de Vigilancia del Río Huasco y anuló la resolución del Servicio de Evaluación Ambiental que había "
            "aprobado la ampliación de extracción subterránea del proyecto minero Quebrada Seca, en la región de Atacama. "
            "La ampliación contemplaba subir la extracción de 45 a 78 litros por segundo durante 12 años. "
            "El fallo, acordado por unanimidad, concluyó que la evaluación no midió el efecto acumulado sobre tres "
            "pozos de agua potable rural de Alto del Carmen. La presidenta de la junta de regantes, Lucía Campillay, "
            "dijo: \"Con el río en mínimos históricos, autorizar más bombeo sin revisar los pozos vecinos era un absurdo\". "
            "Desde la empresa Minera Quebrada Seca señalaron en un comunicado que estudiarán la sentencia y no descartaron "
            "acudir a la Corte Suprema dentro del plazo legal de 15 días hábiles. El Servicio de Evaluación Ambiental "
            "informó que retrotraerá el expediente a la etapa de observaciones técnicas si el fallo queda firme."
        ),
        "restricciones": {
            "min_palabras": 260,
            "max_palabras": 400,
            "hechos_obligatorios": [
                "Antofagasta", "22 de agosto", "Río Huasco", "Quebrada Seca", "Atacama",
                "45", "78 litros por segundo", "12 años", "Alto del Carmen", "Lucía Campillay",
                "Corte Suprema", "15 días hábiles",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v5-noticia-02",
        "categoria": "noticia",
        "system": (
            "Eres periodista de un diario del sur de Chile. Escribes noticias claras y directas con foco en datos "
            "útiles para el lector, usando solo la pauta."
        ),
        "user": (
            "Redacta una noticia de 260 a 360 palabras (prosa corrida, sin subtítulos) con estos datos. "
            "Hechos: a partir del lunes 1 de abril, el pasaje en bus interurbano entre Valdivia y Osorno subirá de "
            "4.200 a 4.800 pesos en horario normal, un alza de 14,3% anunciada por las tres líneas que operan el "
            "terminal de calle Anfión Muñoz. El pase estudiantil mantendrá la tarifa rebajada de 2.100 pesos de lunes "
            "a viernes con credencial vigente. El presidente de la Asociación de Empresarios de Buses Los Ríos, "
            "Marcos Alvarado, explicó que el ajuste responde al aumento del diésel y de los peajes en la Ruta 5 Sur "
            "durante los últimos 18 meses. \"Llevábamos año y medio absorbiendo costos sin mover el boleto\", afirmó. "
            "Desde la agrupación de usuarios Pasajeros del Sur, su vocera Andrea Montecinos criticó que el alza se "
            "avisara con cinco días de anticipación y pidió publicar las frecuencias de fines de semana. La Seremi de "
            "Transportes de Los Ríos recordó que las tarifas interurbanas son libres, pero anunció fiscalizaciones "
            "durante la primera semana de abril para verificar que los valores estén visibles en boletería y que se "
            "respete el descuento estudiantil."
        ),
        "restricciones": {
            "min_palabras": 245,
            "max_palabras": 380,
            "hechos_obligatorios": [
                "1 de abril", "Valdivia", "Osorno", "4.200", "4.800 pesos", "14,3%",
                "Anfión Muñoz", "2.100 pesos", "Marcos Alvarado", "18 meses",
                "Andrea Montecinos", "Seremi de Transportes",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    # --- 2 Columnas difíciles (ironía cultural/urbana + voz sobria anti-plantilla) ---
    {
        "id": "v5-columna-01",
        "categoria": "columna",
        "system": (
            "Eres columnista de cultura y ciudad en un medio chileno. Escribes con observación callejera, ironía seca "
            "y prosa suelta, sin subtítulos ni moralejas."
        ),
        "user": (
            "Escribe una columna de 480 a 640 palabras sobre la costumbre inmobiliaria en Santiago de rebautizar "
            "cuadras de toda la vida con nombres en inglés (\"New Ñuñoa\", \"District\", \"Smart Living\") mientras se "
            "venden departamentos estudio de menos de 25 metros cuadrados con cocina integrada al dormitorio. "
            "Usa ironía seca sin anunciarla, aterriza el texto en la ciudad real y evita inventar cifras de estudios o encuestas."
        ),
        "restricciones": {
            "min_palabras": 450,
            "max_palabras": 670,
            "hechos_obligatorios": ["Santiago", "25 metros cuadrados"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v5-columna-02",
        "categoria": "columna",
        "system": (
            "Escribes columnas de opinión para un diario chileno. Argumentas desde situaciones concretas y mecanismos "
            "reales sin caer en esquemas escolares ni frases hechas."
        ),
        "user": (
            "Columna de 480 a 640 palabras sobre las licencias médicas rechazadas y los trámites ante la Compin y la "
            "Suseso en Chile: trabajadores con reposo real que pasan meses apelando sin recibir su subsidio, mientras el "
            "sistema intenta perseguir el fraude de unos pocos castigando a todos por igual. Propón un cambio concreto "
            "de procedimiento. Sin cifras inventadas."
        ),
        "restricciones": {
            "min_palabras": 450,
            "max_palabras": 670,
            "hechos_obligatorios": ["Compin", "Suseso"],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    # --- 2 Encargos de formato JSON estricto ---
    {
        "id": "v5-formato-01",
        "categoria": "formato",
        "system": (
            "Eres un sistema de redacción estructurada en español de Chile. Si se pide JSON, entregas únicamente un "
            "objeto JSON válido, sin bloques de código ni texto alrededor."
        ),
        "user": (
            "Redacta una nota breve de 55 a 85 palabras con estos datos y devuélvela únicamente en un objeto JSON con "
            "las claves \"texto\", \"n_palabras\" (conteo exacto de palabras de \"texto\"), \"actores\" (lista de "
            "instituciones nombradas) y \"plazo\" (string). Hechos: la Municipalidad de Viña del Mar cerrará el tránsito "
            "en avenida Perú entre las calles 1 Norte y 8 Norte desde el viernes 15 de noviembre a las 20:00 hasta el "
            "domingo 17 a las 22:00 por trabajos de reparación de veredas coordinados con el Serviu de Valparaíso. "
            "El desvío para vehículos particulares será por avenida San Martín."
        ),
        "restricciones": {
            "formato_json": True,
            "min_palabras": 50,
            "max_palabras": 115,
            "claves_json": ["texto", "n_palabras", "actores", "plazo"],
            "hechos_obligatorios": ["Viña del Mar", "Perú", "15 de noviembre", "20:00", "22:00", "Serviu", "San Martín"],
        },
    },
    {
        "id": "v5-formato-02",
        "categoria": "formato",
        "system": (
            "Eres un sistema de redacción estructurada en español de Chile. Si se pide JSON, entregas únicamente un "
            "objeto JSON válido, sin bloques de código ni texto alrededor."
        ),
        "user": (
            "Con estos datos, entrega solo un JSON con las claves \"titular\" (máximo 12 palabras), \"bajada\" (una "
            "oración de máximo 30 palabras), \"comunas\" (lista de 3 strings) y \"monto_millones\" (número entero). "
            "Datos: el Ministerio de Vivienda y Urbanismo asignó 1.450 millones de pesos del programa de pavimentación "
            "participativa para mejorar 18 pasajes en Talca, Curicó y Linares durante el primer semestre de 2024."
        ),
        "restricciones": {
            "formato_json": True,
            "max_palabras": 65,
            "claves_json": ["titular", "bajada", "comunas", "monto_millones"],
            "hechos_obligatorios": ["1.450", "18", "Talca", "Curicó", "Linares"],
        },
    },
    # --- 2 Casos profesionales difíciles (minuta en prosa corrida + comunicado crisis) ---
    {
        "id": "v5-minuta-prosa-01",
        "categoria": "minuta",
        "system": (
            "Eres jefe de proyectos de ingeniería en Chile. Redactas informes ejecutivos precisos para directorio, "
            "respetando estrictamente el formato solicitado."
        ),
        "user": (
            "Informe ejecutivo de avance en párrafos continuos (150 a 220 palabras, estrictamente SIN título, SIN intertítulos "
            "ni viñetas) para el directorio sobre el recambio de techumbre en la planta de frío de Valdivia. "
            "Datos: avance físico del 65% sobre 1.200 metros cuadrados; atraso de 12 días por lluvias continuas en junio "
            "y demora en el despacho de planchas aislantes desde Talcahuano; nueva fecha de entrega 29 de agosto; "
            "costo ejecutado de 74 millones de pesos de un presupuesto aprobado de 112 millones; responsable del plan "
            "de recuperación de turnos, ingeniero Andrés Riquelme. No inventes datos ni metas adicionales."
        ),
        "restricciones": {
            "min_palabras": 140,
            "max_palabras": 230,
            "hechos_obligatorios": [
                "Valdivia", "65%", "1.200", "12 días", "Talcahuano",
                "29 de agosto", "74 millones", "112 millones", "Andrés Riquelme",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
    {
        "id": "v5-comunicado-crisis-01",
        "categoria": "comunicado",
        "system": (
            "Eres responsable de atención a clientes en una empresa chilena de servicios empresariales. "
            "Escribes comunicados directos, honestos y sobrios ante errores propios."
        ),
        "user": (
            "Comunicado formal a clientes (120 a 185 palabras, trato consistente de ustedes, sin subtítulos ni viñetas) "
            "por un error de facturación ocurrido el martes 8 de octubre que emitió facturas duplicadas a 340 empresas "
            "clientes por el ciclo de septiembre. Pide disculpas directas sin dramatismo ni excusas largas, informa que "
            "las notas de crédito ya fueron emitidas automáticamente y llegarán al correo de facturación antes de las "
            "18:00 de hoy, que ningún cobro automático fue procesado dos veces, y entrega el canal de ayuda "
            "facturacion@cobro.invalid y el teléfono +XX X TEL-103 SIM-1003. Firma: Gerencia de Operaciones, CobroFicticio."
        ),
        "restricciones": {
            "min_palabras": 110,
            "max_palabras": 195,
            "hechos_obligatorios": [
                "8 de octubre", "340", "septiembre", "18:00",
                "facturacion@cobro.invalid", "TEL-103 SIM-1003", "CobroFicticio",
            ],
            "formato_json": False,
            "permitir_markdown": False,
        },
    },
]


def cargar_revisor():
    spec = importlib.util.spec_from_file_location("revisar_v5b", RUTA_REVISOR)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    rv = cargar_revisor()
    base_24 = [json.loads(l) for l in RUTA_TORNEO_24.read_text(encoding="utf-8").splitlines() if l.strip()]
    todos = base_24 + NUEVOS_16
    assert len(todos) == 40, f"Esperaba 40 prompts, hay {len(todos)}"
    assert len({r["id"] for r in todos}) == 40, "IDs duplicados"

    # Validar cobertura de hechos obligatorios y cero fuga de 5-gramas con SKILL.md
    skill_txt = RUTA_SKILL.read_text(encoding="utf-8")
    toks_skill = rv.tokenizar(rv.plegar(skill_txt))
    ng_skill = {tuple(toks_skill[i : i + 5]) for i in range(len(toks_skill) - 4)}

    for r in todos:
        u_pleg = rv.plegar(r["user"])
        for h in r.get("restricciones", {}).get("hechos_obligatorios", []):
            assert rv.plegar(str(h)) in u_pleg, f"Hecho obligatorio ausente de prompt {r['id']}"
        toks_u = rv.tokenizar(u_pleg)
        ng_u = {tuple(toks_u[i : i + 5]) for i in range(len(toks_u) - 4)}
        solape = ng_skill & ng_u
        assert not solape, f"Fuga de 5-grama con SKILL.md en {r['id']}: {solape}"

    RUTA_SALIDA.parent.mkdir(parents=True, exist_ok=True)
    with RUTA_SALIDA.open("w", encoding="utf-8") as fh:
        for r in todos:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    cats = Counter(r["categoria"] for r in todos)
    print(f"Escrito {RUTA_SALIDA.relative_to(RAIZ)} ({len(todos)} prompts, {len(cats)} géneros):")
    for k, v in sorted(cats.items()):
        print(f"  {k:14s}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
