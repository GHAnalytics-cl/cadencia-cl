"""Plantillas de síntesis para Cadencia-CL. Solo se sintetiza el lado del *input*.

Regla del proyecto: el mensaje ``assistant`` de cada ejemplo de entrenamiento es
siempre un texto humano real (o un extracto literal y determinista de él, en las
anclas de formato). Lo que un LLM local genera vía oMLX son únicamente insumos:
borradores rígidos para reescribir y *briefs* factuales para redactar desde cero.

Tres tareas:

``reescritura`` (A)
    Un LLM local convierte el texto humano en un borrador acartonado, con tics de IA,
    sin tocar hechos, nombres, fechas ni cifras. El ejemplo final es
    ``user = instrucción variada + borrador`` → ``assistant = texto humano``.

``desde_brief`` (B)
    Un LLM local extrae un brief factual (hechos, tesis, tono, audiencia). El ejemplo
    final lleva un *system prompt* realista de redacción chilena, el brief renderizado
    en uno de varios formatos, y el texto humano como respuesta.

``anclas_formato`` (C)
    Ejemplos breves y deterministas (sin LLM) que preservan el seguimiento de
    instrucciones: JSON válido, límite estricto de palabras, listas solo cuando se
    piden. El objetivo se deriva literalmente del texto humano.

Las funciones ``prompt_*`` devuelven mensajes en formato OpenAI (``role``/``content``),
compatibles con el endpoint ``/v1/chat/completions`` de oMLX. Los parámetros de
generación sugeridos están en :data:`PARAMETROS_OMLX`.
"""

from __future__ import annotations

import json
import random
import re
from collections.abc import Mapping
from typing import Any, Literal

from cadencia_cl.slopbench import dividir_oraciones, plegar

Mensaje = dict[str, str]
Tarea = Literal["reescritura", "desde_brief", "anclas_formato"]

__all__ = [
    "ESTILOS_RIGIDOS",
    "GENEROS",
    "PARAMETROS_OMLX",
    "PROPORCIONES_DEFECTO",
    "SYSTEM_PROMPTS_CHILE",
    "asignar_tareas",
    "construir_ejemplo_desde_brief",
    "construir_ejemplo_reescritura",
    "contar_palabras",
    "elegir_system_prompt",
    "extraer_hechos_verificables",
    "generar_ancla_formato",
    "generar_instruccion_variada",
    "instruccion_desde_brief",
    "instruccion_reescritura",
    "parsear_brief",
    "prompt_borrador_rigido",
    "prompt_extraer_brief",
    "validar_ancla",
    "verificar_preservacion",
]

# Cadence-9B usa ~8-10 % de anclas de formato; el resto se reparte entre A y B.
PROPORCIONES_DEFECTO: dict[str, float] = {
    "reescritura": 0.55,
    "desde_brief": 0.36,
    "anclas_formato": 0.09,
}

# Parámetros sugeridos para oMLX (API compatible con OpenAI). Siempre con max_tokens
# explícito y razonamiento desactivado: queremos el borrador, no la deliberación.
# Verifica ``response_format`` con una sonda de esquema antes de correr en lote.
PARAMETROS_OMLX: dict[str, dict[str, Any]] = {
    "borrador": {
        "temperature": 0.8,
        "top_p": 0.95,
        "max_tokens": 2048,
        "chat_template_kwargs": {"enable_thinking": False},
    },
    "brief": {
        "temperature": 0.2,
        "top_p": 0.9,
        "max_tokens": 900,
        "response_format": {"type": "json_object"},
        "chat_template_kwargs": {"enable_thinking": False},
    },
}

GENEROS: tuple[str, ...] = (
    "noticia",
    "cronica",
    "reportaje",
    "columna",
    "editorial",
    "entrevista",
    "ensayo",
    "analisis",
)

# ---------------------------------------------------------------------------
# System prompts realistas (como los escribiría una jefatura de redacción)
# ---------------------------------------------------------------------------

SYSTEM_PROMPTS_CHILE: dict[str, str] = {
    "editor_nacional": (
        "Eres redactor de la sección Nacional de un diario de circulación nacional en Santiago. "
        "Escribes notas con la información más importante arriba, oraciones de largo variable y "
        "atribución clara de cada dato. No opinas en las notas informativas. Usas español de Chile "
        "en registro formal, sin modismos ni anglicismos innecesarios."
    ),
    "columnista_economia": (
        "Escribes una columna semanal de economía para un medio chileno. Tus lectores son "
        "profesionales que no son economistas. Explicas con ejemplos concretos del país, citas "
        "cifras con su fuente y defiendes una postura sin caricaturizar a quien piensa distinto. "
        "Entre 600 y 800 palabras, sin subtítulos."
    ),
    "periodista_investigacion": (
        "Trabajas en la unidad de investigación de un medio digital chileno. Escribes con precisión: "
        "cada afirmación tiene respaldo en documentos o fuentes identificadas, distingues lo "
        "comprobado de lo que está en disputa y no adjetivas. El tono es sobrio."
    ),
    "editorialista": (
        "Redactas los editoriales de un diario chileno. El editorial expresa la posición del medio "
        "en primera persona plural implícita, argumenta en pocos párrafos y cierra con una "
        "exigencia concreta, no con una reflexión general. Nada de frases de efecto."
    ),
    "analista_politicas_publicas": (
        "Eres analista en un centro de estudios de políticas públicas en Santiago. Escribes minutas "
        "y artículos de opinión para un público informado: diagnóstico breve, evidencia comparada "
        "cuando existe, costos y alternativas. Evitas la jerga técnica cuando una palabra común basta."
    ),
    "cronista_regional": (
        "Eres periodista de un diario regional del sur de Chile. Cuentas lo que pasa en tu ciudad "
        "con nombres, lugares y voces de la gente del sector. Prefieres la escena concreta a la "
        "declaración oficial y no escribes como si el lector viviera en Santiago."
    ),
    "editora_salud": (
        "Editas la sección de salud y ciencia de un medio chileno. Traduces estudios y datos "
        "sanitarios a un lenguaje claro sin exagerar los hallazgos, mencionas el tamaño y los "
        "límites de cada estudio, y nunca das consejos médicos individuales."
    ),
    "periodista_educacion": (
        "Cubres educación para un diario nacional: colegios, liceos técnicos, universidades y "
        "financiamiento. Escribes para apoderados y profesores, con datos del Mineduc y voces "
        "de las comunidades. Registro formal, cercano, sin tecnicismos de política educativa."
    ),
    "periodista_medioambiente": (
        "Escribes sobre medioambiente y territorio en Chile: agua, sequía, incendios, energía. "
        "Explicas los conflictos con datos y con las razones de cada parte, sin tono de campaña."
    ),
    "redactor_cultura": (
        "Escribes en la sección Cultura de una revista chilena. Reseñas, crónicas y perfiles con "
        "prosa cuidada, frases de largo variable y opinión fundada. Evitas los elogios vacíos."
    ),
    "comunicaciones_institucional": (
        "Trabajas en la dirección de comunicaciones de una universidad chilena. Redactas notas de "
        "prensa y correos institucionales claros, con los datos completos (fecha, lugar, contacto) "
        "y un tono cordial y sobrio. Nada de lenguaje publicitario."
    ),
    "asesor_gerencia": (
        "Asesoras a la gerencia general de una empresa mediana en Santiago. Redactas correos y "
        "documentos internos breves: el punto principal en la primera línea, los datos necesarios "
        "y la acción que se espera de cada destinatario. Trato de usted cuando corresponde."
    ),
    "corresponsal_norte": (
        "Eres corresponsal en Antofagasta para un medio nacional. Cubres minería, migración, "
        "agua y ciudad. Escribes notas directas, con cifras verificables y contexto local."
    ),
    "columnista_ciudad": (
        "Escribes una columna quincenal sobre ciudad y vida urbana en Chile: transporte, vivienda, "
        "espacio público. Partes de una situación concreta y llegas a un argumento. Tono personal "
        "pero no confesional; humor seco cuando cabe."
    ),
}

_PERFILES_POR_GENERO: dict[str, tuple[str, ...]] = {
    "noticia": ("editor_nacional", "cronista_regional", "corresponsal_norte", "periodista_educacion",
                "periodista_medioambiente", "editora_salud"),
    "cronica": ("cronista_regional", "redactor_cultura", "columnista_ciudad"),
    "reportaje": ("periodista_investigacion", "periodista_medioambiente", "periodista_educacion"),
    "columna": ("columnista_economia", "columnista_ciudad", "analista_politicas_publicas"),
    "editorial": ("editorialista",),
    "entrevista": ("editor_nacional", "redactor_cultura"),
    "ensayo": ("analista_politicas_publicas", "redactor_cultura"),
    "analisis": ("analista_politicas_publicas", "columnista_economia", "periodista_investigacion"),
    "correo": ("asesor_gerencia", "comunicaciones_institucional"),
}


def elegir_system_prompt(genero: str | None, rng: random.Random) -> str:
    """System prompt coherente con el género; si no hay género, uno cualquiera."""
    ids = _PERFILES_POR_GENERO.get(_normalizar_genero(genero) or "", tuple(SYSTEM_PROMPTS_CHILE))
    return SYSTEM_PROMPTS_CHILE[rng.choice(ids)]


def _normalizar_genero(genero: str | None) -> str | None:
    if not genero:
        return None
    g = plegar(genero).strip()
    alias = {"opinion": "columna", "nota": "noticia", "informe": "analisis", "carta": "columna"}
    g = alias.get(g, g)
    return g if g in _PERFILES_POR_GENERO else None


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def contar_palabras(texto: str) -> int:
    """Conteo convencional por espacios (el mismo que usaría un editor o un juez)."""
    return len(texto.split())


def asignar_tareas(
    n: int,
    *,
    semilla: int = 0,
    proporciones: Mapping[str, float] = PROPORCIONES_DEFECTO,
) -> list[str]:
    """Asigna una tarea a cada uno de ``n`` textos con cuotas exactas y orden reproducible."""
    total = sum(proporciones.values())
    claves = list(proporciones)
    cuotas = {k: int(n * proporciones[k] / total) for k in claves}
    # Reparte el resto por mayor parte fraccionaria.
    resto = n - sum(cuotas.values())
    fracciones = sorted(claves, key=lambda k: (n * proporciones[k] / total) % 1, reverse=True)
    for k in fracciones[:resto]:
        cuotas[k] += 1
    tareas = [k for k in claves for _ in range(cuotas[k])]
    random.Random(semilla).shuffle(tareas)
    return tareas


_MESES = r"(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)"
_RE_FECHA = re.compile(rf"\b\d{{1,2}} de {_MESES}(?: de(?:l)? \d{{4}})?\b|\b{_MESES} de(?:l)? \d{{4}}\b", re.IGNORECASE)
_RE_CIFRA = re.compile(
    r"(?<![\w.,])(?:US\$|\$)?\s?\d{1,3}(?:\.\d{3})+(?:,\d+)?(?:\s?%)?"
    r"|(?<![\w.,])(?:US\$|\$)?\s?\d+(?:,\d+)?(?:\s?%)?"
    r"(?:\s(?:mil(?:lones)?(?: de (?:pesos|dólares|UF))?|millones|UF|pesos|dólares|kilómetros|km|metros|hectáreas|toneladas|personas|años))?"
)
_RE_NOMBRE_PROPIO = re.compile(
    r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+(?:\s(?:de(?:l)?\s|la\s|los\s)?[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+)*"
)
_RE_CITA = re.compile(r"[\"“«]([^\"”»]{8,300})[\"”»]")
_PALABRAS_FUNCION = frozenset(
    plegar(p)
    for p in (
        "El La Los Las Un Una Unos Unas En De Del Al Por Para Con Sin Sobre Tras Desde Hasta Entre "
        "Pero Aun Así Mientras Cuando Donde Como Que Quien Este Esta Estos Estas Ese Esa Hoy Ayer "
        "Mañana Cada Nadie Alguien Lo Le Les Su Sus Ya No Sí Si Y O Hace Según Durante Ante Tampoco "
        "Además Sin embargo También Incluso Luego Después Antes Hay Se Uno Una Otro Otra Ni"
    ).split()
)


def _inicio_oracion(texto: str, idx: int) -> bool:
    previo = texto[:idx].rstrip()
    return not previo or previo[-1] in ".!?¿¡:\n\"«“—"


def extraer_hechos_verificables(texto: str) -> dict[str, list[str]]:
    """Extrae de forma determinista lo que un borrador NO puede perder.

    - ``cifras``: números con su unidad cuando la tiene (``180 millones de pesos``).
    - ``fechas``: ``12 de marzo de 2019``, ``marzo de 2019``.
    - ``nombres_propios``: secuencias capitalizadas que no inician oración (o de 2+ palabras).
    - ``citas``: texto entre comillas.
    """
    cifras: list[str] = []
    for m in _RE_CIFRA.finditer(texto):
        valor = m.group().strip()
        if valor and valor not in cifras:
            cifras.append(valor)
    fechas = list(dict.fromkeys(m.group() for m in _RE_FECHA.finditer(texto)))
    nombres: list[str] = []
    for m in _RE_NOMBRE_PROPIO.finditer(texto):
        palabras = m.group().split()
        while palabras and plegar(palabras[0]) in _PALABRAS_FUNCION:
            palabras.pop(0)
        if not palabras:
            continue
        candidato = " ".join(palabras)
        multi = len(palabras) >= 2
        if (multi or not _inicio_oracion(texto, m.start())) and candidato not in nombres:
            nombres.append(candidato)
    citas = list(dict.fromkeys(m.group(1).strip() for m in _RE_CITA.finditer(texto)))
    return {"cifras": cifras, "fechas": fechas, "nombres_propios": nombres, "citas": citas}


def _digitos(valor: str) -> str:
    return re.sub(r"\D", "", valor)


def verificar_preservacion(original: str, borrador: str, *, umbral: float = 0.95) -> dict[str, Any]:
    """Comprueba que el borrador conserve cifras, fechas y nombres del original.

    Las cifras se comparan por su secuencia de dígitos (``1.200`` = ``1200``); los
    nombres y fechas, sin tildes ni mayúsculas. Sirve para descartar borradores que
    inventan o pierden datos antes de armar el ejemplo de entrenamiento.
    """
    hechos = extraer_hechos_verificables(original)
    borrador_plegado = plegar(borrador)
    digitos_borrador = set(re.findall(r"\d+", re.sub(r"(?<=\d)[.](?=\d{3})", "", borrador)))
    faltantes: list[str] = []
    revisados = 0
    for cifra in hechos["cifras"]:
        d = _digitos(cifra)
        if not d:
            continue
        revisados += 1
        if d not in digitos_borrador:
            faltantes.append(cifra)
    for item in hechos["fechas"] + hechos["nombres_propios"]:
        revisados += 1
        if plegar(item) not in borrador_plegado:
            faltantes.append(item)
    # Cifras nuevas en el borrador = posible invención.
    digitos_original = set(re.findall(r"\d+", re.sub(r"(?<=\d)[.](?=\d{3})", "", original)))
    inventadas = sorted(digitos_borrador - digitos_original)
    proporcion = 1.0 if revisados == 0 else (revisados - len(faltantes)) / revisados
    return {
        "proporcion": round(proporcion, 3),
        "revisados": revisados,
        "faltantes": faltantes,
        "cifras_nuevas": inventadas,
        "aprobado": proporcion >= umbral and not inventadas,
    }


# ---------------------------------------------------------------------------
# Tarea A: reescritura de borradores rígidos
# ---------------------------------------------------------------------------

ESTILOS_RIGIDOS: dict[str, str] = {
    "chatbot_generico": (
        "el de un asistente de IA genérico: apertura grandilocuente (\"En un mundo cada vez más...\", "
        "\"En la actualidad...\"), muletillas como \"cabe destacar\", \"es importante señalar\" y "
        "\"juega un papel fundamental\", construcciones del tipo \"no se trata solo de X, sino de Y\", "
        "enumeraciones de tres adjetivos abstractos y un cierre con moraleja optimista"
    ),
    "informe_corporativo": (
        "el de un informe de consultora: sustantivos abstractos (\"implementación\", \"optimización\", "
        "\"fortalecimiento\"), voz pasiva, conectores al inicio de casi todas las oraciones (\"Asimismo\", "
        "\"Por otro lado\", \"En este sentido\") y párrafos del mismo largo"
    ),
    "comunicado_institucional": (
        "el de un comunicado institucional acartonado: frases largas y uniformes, adjetivos "
        "laudatorios (\"importante\", \"significativo\", \"relevante\"), la palabra \"compromiso\" "
        "repetida y un cierre que agradece y reafirma la misión"
    ),
    "blog_seo": (
        "el de un artículo de blog optimizado para buscadores: rótulos en negrita seguidos de dos "
        "puntos dentro de los párrafos, preguntas retóricas que se responden solas (\"¿El resultado?\"), "
        "rayas como paréntesis explicativos y frases como \"en este artículo exploraremos\""
    ),
    "ensayo_escolar": (
        "el de un ensayo escolar inflado: \"desde tiempos inmemoriales\", \"a lo largo de la historia\", "
        "repetición de la idea principal con otras palabras, \"en conclusión\" al final y oraciones "
        "que parten casi todas igual"
    ),
    "traduccion_literal": (
        "el de una traducción literal del inglés: calcos como \"hace sentido\", \"toma lugar\", "
        "\"en una base diaria\", posesivos innecesarios, gerundios encadenados y orden de palabras "
        "poco natural en español"
    ),
}

_INTENSIDADES: dict[str, str] = {
    "leve": "Aplica ese estilo con moderación: que se note, pero que el texto siga siendo legible.",
    "media": "Aplica ese estilo de forma evidente en todos los párrafos.",
    "fuerte": "Exagera ese estilo: que el texto suene claramente artificial y rígido.",
}

_SYSTEM_BORRADOR = (
    "Eres una herramienta de generación de datos para entrenar un modelo de redacción. "
    "Tu trabajo es producir versiones deliberadamente rígidas de textos reales. Respondes solo "
    "con el texto pedido, sin títulos agregados, sin comentarios y sin explicar lo que hiciste."
)


def prompt_borrador_rigido(
    texto_humano: str,
    *,
    rng: random.Random,
    estilo: str | None = None,
    intensidad: str | None = None,
) -> list[Mensaje]:
    """Mensajes para que un LLM local (oMLX) produzca el borrador rígido de la Tarea A."""
    estilo = estilo or rng.choice(list(ESTILOS_RIGIDOS))
    intensidad = intensidad or rng.choices(list(_INTENSIDADES), weights=(3, 5, 2))[0]
    hechos = extraer_hechos_verificables(texto_humano)
    lista_hechos = [*hechos["cifras"], *hechos["fechas"], *hechos["nombres_propios"]]
    bloque_hechos = (
        "\n".join(f"- {h}" for h in lista_hechos)
        if lista_hechos
        else "- (no se detectaron cifras ni nombres; conserva igualmente cada dato del texto)"
    )
    palabras = contar_palabras(texto_humano)
    usuario = (
        f"Reescribe el siguiente texto con un estilo rígido y acartonado, {ESTILOS_RIGIDOS[estilo]}.\n"
        f"{_INTENSIDADES[intensidad]}\n\n"
        "Reglas obligatorias:\n"
        "1. Conserva TODOS los hechos: nombres, cargos, lugares, fechas, montos y cifras exactamente "
        "como aparecen. No redondees ni conviertas unidades.\n"
        "2. No inventes datos, citas, fuentes ni cifras nuevas. No agregues contexto que no esté en el original.\n"
        "3. Si hay citas textuales entre comillas, mantenlas palabra por palabra.\n"
        f"4. Extensión similar al original (unas {palabras} palabras, ±25 %).\n"
        "5. Escribe en español. Entrega solo el texto reescrito.\n\n"
        f"Datos que deben aparecer tal cual:\n{bloque_hechos}\n\n"
        f"Texto original:\n<<<\n{texto_humano.strip()}\n>>>"
    )
    return [{"role": "system", "content": _SYSTEM_BORRADOR}, {"role": "user", "content": usuario}]


_SECCIONES = ("Nacional", "Economía", "Regiones", "Opinión", "Ciudad", "Sociedad", "Educación", "Cultura")

_PETICIONES_REESCRITURA: tuple[str, ...] = (
    "Reescribe este texto para que se lea natural, como una nota de diario.",
    "¿Me ayudas a dejar este borrador más natural? Quedó muy acartonado.",
    "Pásalo a limpio. Que suene a periodista y no a informe de consultora.",
    "Este texto lo escribió alguien apurado y quedó rígido. Redáctalo de nuevo con mejor ritmo.",
    "Necesito una versión publicable de esto.",
    "Corrige el tono: está lleno de frases hechas. Déjalo sobrio y directo.",
    "Mejóralo, que no parezca escrito por una máquina.",
    "Edita este borrador como lo haría un buen editor de mesa.",
    "¿Puedes reescribir esto en un español claro, sin frases de relleno?",
    "Reescríbalo con prosa limpia, por favor. Es para la sección {seccion}.",
    "Dale una vuelta a este texto. Lo siento pesado y repetitivo.",
    "Arregla la redacción de esto para publicarlo en {seccion}.",
    "Esto suena a comunicado. Conviértelo en un texto que dé gusto leer.",
    "Hazle una edición de estilo a este borrador.",
    "Reescribe el texto de abajo con oraciones de largo variado y sin muletillas.",
    "Te paso un borrador para {seccion}. Déjalo listo para publicar.",
    "Necesito que este texto suene escrito por una persona. Reescríbelo.",
    "Mi jefa dice que esto parece hecho con ChatGPT. ¿Lo puedes dejar más humano?",
    "Ordena y reescribe este texto. Mantén el contenido, cambia la forma.",
    "Quiero este texto con mejor cadencia y menos adornos.",
)

_RESTRICCIONES_REESCRITURA: tuple[str, ...] = (
    "No inventes datos ni agregues cifras que no estén.",
    "Respeta nombres, fechas y montos tal cual.",
    "Sin títulos, sin negritas y sin listas.",
    "Mantén más o menos el mismo largo.",
    "Nada de moralejas al final.",
    "Que cada párrafo aporte algo nuevo.",
    "Evita las rayas como paréntesis.",
    "Español de Chile, registro formal.",
    "No cambies el sentido de las citas.",
    "Puedes reordenar los párrafos si mejora la lectura.",
)

_CIERRES: tuple[str, ...] = ("", "", "", "Gracias.", "Te lo encargo.", "Muchas gracias.", "Gracias de antemano.")

_ENVOLTURAS: tuple[str, ...] = (
    "{instruccion}\n\n{texto}",
    "{instruccion}\n\n---\n{texto}\n---",
    "{instruccion}\n\nBorrador:\n{texto}",
    "{instruccion}\n\nTexto:\n\"\"\"\n{texto}\n\"\"\"",
    "{texto}\n\n{instruccion}",
    "{instruccion}\n\n<texto>\n{texto}\n</texto>",
)


def instruccion_reescritura(borrador: str, *, rng: random.Random, seccion: str | None = None) -> str:
    """Instrucción de usuario variada que pide reescribir ``borrador`` en prosa natural."""
    seccion = seccion or rng.choice(_SECCIONES)
    partes = [rng.choice(_PETICIONES_REESCRITURA).format(seccion=seccion)]
    k = rng.choices((0, 1, 2), weights=(3, 4, 2))[0]
    partes.extend(rng.sample(_RESTRICCIONES_REESCRITURA, k))
    cierre = rng.choice(_CIERRES)
    if cierre:
        partes.append(cierre)
    instruccion = " ".join(partes)
    return rng.choice(_ENVOLTURAS).format(instruccion=instruccion, texto=borrador.strip())


def construir_ejemplo_reescritura(
    texto_humano: str,
    borrador: str,
    *,
    rng: random.Random,
    genero: str | None = None,
    prob_system: float = 0.35,
    meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Ejemplo SFT de la Tarea A: borrador sintético en el input, texto humano como target."""
    mensajes: list[Mensaje] = []
    if rng.random() < prob_system:
        mensajes.append({"role": "system", "content": elegir_system_prompt(genero, rng)})
    mensajes.append({"role": "user", "content": instruccion_reescritura(borrador, rng=rng)})
    mensajes.append({"role": "assistant", "content": texto_humano.strip()})
    return {"tarea": "reescritura", "messages": mensajes, "meta": dict(meta or {})}


# ---------------------------------------------------------------------------
# Tarea B: redacción desde brief
# ---------------------------------------------------------------------------

_CLAVES_BRIEF = ("hechos_clave", "tesis", "angulo", "tono", "audiencia", "genero")

_SYSTEM_BRIEF = (
    "Eres un editor que prepara encargos de redacción. Lees un texto publicado y extraes la "
    "información que un periodista necesitaría para escribirlo desde cero. Respondes solo con "
    "un objeto JSON válido, sin texto antes ni después."
)


def prompt_extraer_brief(texto_humano: str, *, genero: str | None = None) -> list[Mensaje]:
    """Mensajes para que un LLM local extraiga el brief factual de la Tarea B (JSON)."""
    pista = f"El texto es una pieza de género «{genero}». " if genero else ""
    usuario = (
        f"{pista}Lee el texto y devuelve un JSON con estas claves:\n"
        "- \"hechos_clave\": lista de 3 a 8 hechos concretos, cada uno en una oración breve, "
        "con nombres, cifras y fechas copiados exactamente del texto.\n"
        "- \"tesis\": la idea central o el ángulo del texto en una oración (si es informativo, "
        "qué es lo noticioso).\n"
        "- \"angulo\": desde dónde se cuenta (por ejemplo, los afectados, el costo fiscal, la "
        "historia del lugar).\n"
        "- \"tono\": dos o tres palabras (por ejemplo, \"sobrio, crítico\").\n"
        "- \"audiencia\": a quién está dirigido.\n"
        f"- \"genero\": uno de {', '.join(GENEROS)}.\n\n"
        "No copies frases completas del texto salvo nombres y cifras. No agregues información "
        "que no esté en el texto.\n\n"
        f"Texto:\n<<<\n{texto_humano.strip()}\n>>>"
    )
    return [{"role": "system", "content": _SYSTEM_BRIEF}, {"role": "user", "content": usuario}]


def parsear_brief(respuesta: str) -> dict[str, Any]:
    """Extrae y valida el JSON del brief, tolerando bloques ```json y texto alrededor."""
    limpio = re.sub(r"```(?:json)?", "", respuesta).strip()
    inicio, fin = limpio.find("{"), limpio.rfind("}")
    if inicio == -1 or fin <= inicio:
        raise ValueError("la respuesta no contiene un objeto JSON")
    datos = json.loads(limpio[inicio : fin + 1])
    if not isinstance(datos, dict):
        raise TypeError("el brief debe ser un objeto JSON")
    hechos = datos.get("hechos_clave")
    if isinstance(hechos, str):
        hechos = [h.strip(" -•") for h in hechos.split("\n") if h.strip()]
    if not isinstance(hechos, list) or not hechos:
        raise ValueError("el brief no trae hechos_clave")
    brief: dict[str, Any] = {"hechos_clave": [str(h).strip() for h in hechos if str(h).strip()]}
    for clave in _CLAVES_BRIEF[1:]:
        valor = datos.get(clave)
        brief[clave] = str(valor).strip() if valor else ""
    brief["genero"] = _normalizar_genero(brief["genero"]) or brief["genero"] or ""
    return brief


def _extension(n: int, rng: random.Random) -> str:
    redondo = max(50, round(n / 50.0) * 50)
    opciones = (
        f"unas {redondo} palabras",
        f"entre {max(50, redondo - 50)} y {redondo + 50} palabras",
        f"alrededor de {redondo} palabras",
        f"máximo {redondo + 100} palabras",
        f"{redondo} palabras aprox.",
    )
    return rng.choice(opciones)


def _formato_brief_encargo(brief: Mapping[str, Any], ext: str, rng: random.Random) -> str:
    genero = brief.get("genero") or "nota"
    hechos = "; ".join(h.rstrip(".") for h in brief["hechos_clave"])
    texto = f"Necesito una {genero} de {ext}. "
    if brief.get("tesis"):
        texto += f"La idea central: {brief['tesis'].rstrip('.')}. "
    texto += f"Los datos que tienes que usar: {hechos}."
    if brief.get("audiencia"):
        texto += f" Está pensada para {brief['audiencia'].rstrip('.')}."
    if brief.get("tono"):
        texto += f" Tono {brief['tono'].rstrip('.')}."
    return texto


def _formato_brief_ficha(brief: Mapping[str, Any], ext: str, rng: random.Random) -> str:
    lineas = [rng.choice(("Encargo:", "Pauta:", "Ficha de la nota:", "Brief:"))]
    if brief.get("genero"):
        lineas.append(f"Género: {brief['genero']}")
    if brief.get("tesis"):
        lineas.append(f"Tesis: {brief['tesis']}")
    if brief.get("angulo"):
        lineas.append(f"Ángulo: {brief['angulo']}")
    lineas.append("Hechos:")
    lineas.extend(f"- {h}" for h in brief["hechos_clave"])
    if brief.get("tono"):
        lineas.append(f"Tono: {brief['tono']}")
    if brief.get("audiencia"):
        lineas.append(f"Público: {brief['audiencia']}")
    lineas.append(f"Extensión: {ext}")
    lineas.append(rng.choice(("Escríbela en prosa corrida.", "Sin subtítulos.", "Texto corrido, sin listas.", "")))
    return "\n".join(l for l in lineas if l)


def _formato_brief_editor(brief: Mapping[str, Any], ext: str, rng: random.Random) -> str:
    saludo = rng.choice(("Hola,", "Oye,", "Buenas,", ""))
    genero = brief.get("genero") or "nota"
    cuerpo = (
        f"{saludo} te encargo una {genero} para mañana, {ext}. "
        f"{(brief.get('tesis') or '').rstrip('.')}{'.' if brief.get('tesis') else ''} "
        "Te paso lo que tenemos:\n"
        + "\n".join(f"- {h}" for h in brief["hechos_clave"])
    )
    if brief.get("angulo"):
        cuerpo += f"\nOjo con el ángulo: {brief['angulo'].rstrip('.')}."
    return cuerpo.strip()


def _formato_brief_pregunta(brief: Mapping[str, Any], ext: str, rng: random.Random) -> str:
    genero = brief.get("genero") or "texto"
    hechos = "\n".join(f"{i}. {h}" for i, h in enumerate(brief["hechos_clave"], start=1))
    extra = f" con este enfoque: {brief['tesis'].rstrip('.')}" if brief.get("tesis") else ""
    return f"¿Puedes escribir una {genero} de {ext}{extra}? Usa estos datos y no agregues otros:\n{hechos}"


_FORMATOS_BRIEF = (_formato_brief_encargo, _formato_brief_ficha, _formato_brief_editor, _formato_brief_pregunta)


def instruccion_desde_brief(brief: Mapping[str, Any], *, rng: random.Random, n_palabras: int) -> str:
    """Renderiza el brief en uno de varios formatos de encargo realistas."""
    if not brief.get("hechos_clave"):
        raise ValueError("el brief no trae hechos_clave")
    return rng.choice(_FORMATOS_BRIEF)(brief, _extension(n_palabras, rng), rng)


def construir_ejemplo_desde_brief(
    texto_humano: str,
    brief: Mapping[str, Any],
    *,
    rng: random.Random,
    meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Ejemplo SFT de la Tarea B: system prompt realista + brief → texto humano."""
    texto = texto_humano.strip()
    mensajes: list[Mensaje] = [
        {"role": "system", "content": elegir_system_prompt(brief.get("genero"), rng)},
        {"role": "user", "content": instruccion_desde_brief(brief, rng=rng, n_palabras=contar_palabras(texto))},
        {"role": "assistant", "content": texto},
    ]
    return {"tarea": "desde_brief", "messages": mensajes, "meta": dict(meta or {})}


# ---------------------------------------------------------------------------
# Tarea C: anclas de formato (deterministas, sin LLM)
# ---------------------------------------------------------------------------

SUBTIPOS_ANCLA: tuple[str, ...] = ("json_hechos", "limite_palabras", "lista_explicita", "json_resumen", "una_oracion")


def _oraciones_prosa(texto: str) -> list[str]:
    return [o for o in dividir_oraciones(texto) if contar_palabras(o) >= 4]


def _lead(texto: str, max_palabras: int) -> str | None:
    """Oraciones iniciales completas que caben en ``max_palabras`` (extracto literal)."""
    seleccion: list[str] = []
    total = 0
    for o in _oraciones_prosa(texto):
        n = contar_palabras(o)
        if total + n > max_palabras:
            break
        seleccion.append(o)
        total += n
    return " ".join(seleccion) if seleccion else None


def _envolver_fuente(instruccion: str, texto: str, rng: random.Random) -> str:
    plantilla = rng.choice(
        ("{i}\n\n{t}", "{i}\n\nTexto:\n{t}", "{t}\n\n{i}", "{i}\n\n---\n{t}\n---")
    )
    return plantilla.format(i=instruccion, t=texto.strip())


def _ancla_json_hechos(texto: str, rng: random.Random) -> dict[str, Any] | None:
    hechos = extraer_hechos_verificables(texto)
    oraciones = _oraciones_prosa(texto)
    if not oraciones or not (hechos["cifras"] or hechos["nombres_propios"]):
        return None
    objetivo = {
        "cifras": hechos["cifras"],
        "fechas": hechos["fechas"],
        "nombres_propios": hechos["nombres_propios"],
        "primera_oracion": oraciones[0],
    }
    instruccion = rng.choice(
        (
            (
                "Devuelve solo un JSON válido con las claves \"cifras\", \"fechas\", \"nombres_propios\" "
                "(listas, en el orden en que aparecen) y \"primera_oracion\" (copiada tal cual). Nada más."
            ),
            (
                "Extrae del texto las cifras, las fechas y los nombres propios, en orden de aparición, más su "
                "primera oración literal. Responde únicamente con JSON: "
                "{\"cifras\": [], \"fechas\": [], \"nombres_propios\": [], \"primera_oracion\": \"\"}."
            ),
        )
    )
    return {
        "subtipo": "json_hechos",
        "usuario": _envolver_fuente(instruccion, texto, rng),
        "objetivo": json.dumps(objetivo, ensure_ascii=False),
        "verificacion": {"formato_json": True, "claves": list(objetivo), "max_palabras": None},
    }


def _ancla_limite_palabras(texto: str, rng: random.Random) -> dict[str, Any] | None:
    for limite in rng.sample((40, 50, 60, 80, 100), 5):
        lead = _lead(texto, limite)
        if lead and contar_palabras(lead) >= limite // 3:
            instruccion = rng.choice(
                (
                    f"Resume lo esencial de este texto en {limite} palabras como máximo, usando sus propias oraciones iniciales.",
                    f"Dame el arranque de esta nota en no más de {limite} palabras. Sin agregar nada.",
                    f"Necesito un extracto de máximo {limite} palabras con lo principal del texto. Límite estricto.",
                )
            )
            return {
                "subtipo": "limite_palabras",
                "usuario": _envolver_fuente(instruccion, texto, rng),
                "objetivo": lead,
                "verificacion": {"formato_json": False, "claves": [], "max_palabras": limite},
            }
    return None


def _ancla_lista(texto: str, rng: random.Random) -> dict[str, Any] | None:
    oraciones = _oraciones_prosa(texto)
    con_cifras = [o for o in oraciones if re.search(r"\d", o)]
    if len(con_cifras) >= 2:
        items = con_cifras[:6]
        instruccion = "Haz una lista con guiones de las oraciones del texto que contienen cifras, copiadas tal cual."
    elif len(oraciones) >= 3:
        n = min(len(oraciones), rng.choice((3, 4)))
        items = oraciones[:n]
        instruccion = f"Enumera en una lista con guiones las primeras {n} oraciones del texto, una por línea, sin cambiarlas."
    else:
        return None
    return {
        "subtipo": "lista_explicita",
        "usuario": _envolver_fuente(instruccion, texto, rng),
        "objetivo": "\n".join(f"- {o}" for o in items),
        "verificacion": {"formato_json": False, "claves": [], "max_palabras": None, "lista": len(items)},
    }


def _ancla_json_resumen(texto: str, rng: random.Random) -> dict[str, Any] | None:
    limite = rng.choice((50, 60, 80))
    lead = _lead(texto, limite)
    if not lead:
        return None
    objetivo = {"resumen": lead, "palabras": contar_palabras(lead)}
    instruccion = (
        f"Responde solo con un objeto JSON con dos claves: \"resumen\" (las oraciones iniciales del texto, "
        f"máximo {limite} palabras) y \"palabras\" (el número de palabras del resumen)."
    )
    return {
        "subtipo": "json_resumen",
        "usuario": _envolver_fuente(instruccion, texto, rng),
        "objetivo": json.dumps(objetivo, ensure_ascii=False),
        "verificacion": {"formato_json": True, "claves": list(objetivo), "max_palabras_campo": ["resumen", limite]},
    }


def _ancla_una_oracion(texto: str, rng: random.Random) -> dict[str, Any] | None:
    oraciones = _oraciones_prosa(texto)
    if not oraciones or contar_palabras(oraciones[0]) > 45:
        return None
    instruccion = rng.choice(
        (
            "Copia la oración con que parte este texto. Solo esa oración.",
            "¿Cuál es la primera oración del texto? Respóndeme solo con ella, sin comillas.",
        )
    )
    return {
        "subtipo": "una_oracion",
        "usuario": _envolver_fuente(instruccion, texto, rng),
        "objetivo": oraciones[0],
        "verificacion": {"formato_json": False, "claves": [], "max_palabras": 45, "una_oracion": True},
    }


_GENERADORES_ANCLA = {
    "json_hechos": _ancla_json_hechos,
    "limite_palabras": _ancla_limite_palabras,
    "lista_explicita": _ancla_lista,
    "json_resumen": _ancla_json_resumen,
    "una_oracion": _ancla_una_oracion,
}


def generar_ancla_formato(
    texto_humano: str,
    *,
    rng: random.Random,
    subtipo: str | None = None,
    meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Ejemplo de la Tarea C. Prueba el subtipo pedido (o uno al azar) y luego los demás."""
    orden = list(SUBTIPOS_ANCLA)
    rng.shuffle(orden)
    if subtipo:
        if subtipo not in _GENERADORES_ANCLA:
            raise ValueError(f"subtipo desconocido: {subtipo}")
        orden.remove(subtipo)
        orden.insert(0, subtipo)
    for nombre in orden:
        crudo = _GENERADORES_ANCLA[nombre](texto_humano, rng)
        if crudo is not None:
            return {
                "tarea": "anclas_formato",
                "subtipo": crudo["subtipo"],
                "messages": [
                    {"role": "user", "content": crudo["usuario"]},
                    {"role": "assistant", "content": crudo["objetivo"]},
                ],
                "verificacion": crudo["verificacion"],
                "meta": dict(meta or {}),
            }
    raise ValueError("el texto es demasiado corto para generar un ancla de formato")


def validar_ancla(ejemplo: Mapping[str, Any]) -> bool:
    """Verifica que el objetivo cumpla la restricción de formato que declara."""
    objetivo: str = ejemplo["messages"][-1]["content"]
    v: Mapping[str, Any] = ejemplo["verificacion"]
    if v.get("formato_json"):
        try:
            datos = json.loads(objetivo)
        except json.JSONDecodeError:
            return False
        if not isinstance(datos, dict) or list(datos) != list(v.get("claves", [])):
            return False
        campo = v.get("max_palabras_campo")
        if campo and contar_palabras(str(datos[campo[0]])) > campo[1]:
            return False
        if "palabras" in datos and "resumen" in datos and datos["palabras"] != contar_palabras(datos["resumen"]):
            return False
    max_palabras = v.get("max_palabras")
    if max_palabras and contar_palabras(objetivo) > max_palabras:
        return False
    if v.get("lista"):
        lineas = objetivo.split("\n")
        if len(lineas) != v["lista"] or not all(l.startswith("- ") for l in lineas):
            return False
    if v.get("una_oracion") and len(dividir_oraciones(objetivo)) != 1:
        return False
    return bool(objetivo.strip())


# ---------------------------------------------------------------------------
# Despacho general
# ---------------------------------------------------------------------------


def generar_instruccion_variada(tarea: str, *, rng: random.Random, **kwargs: Any) -> str:
    """Punto único para obtener una instrucción de usuario variada según la tarea.

    - ``reescritura``: requiere ``borrador``.
    - ``desde_brief``: requiere ``brief`` y ``n_palabras``.
    - ``anclas_formato``: requiere ``texto``; devuelve el mensaje de usuario del ancla.
    """
    if tarea == "reescritura":
        return instruccion_reescritura(kwargs["borrador"], rng=rng, seccion=kwargs.get("seccion"))
    if tarea == "desde_brief":
        return instruccion_desde_brief(kwargs["brief"], rng=rng, n_palabras=int(kwargs["n_palabras"]))
    if tarea == "anclas_formato":
        return generar_ancla_formato(kwargs["texto"], rng=rng, subtipo=kwargs.get("subtipo"))["messages"][0]["content"]
    raise ValueError(f"tarea desconocida: {tarea}")

