"""SlopBench-CL: analizador determinista de IA-ismos y cadencia para prosa en español chileno.

No llama a ningún LLM ni a detectores externos: todo se calcula con expresiones
regulares, conteos y estadística simple sobre el texto. El objetivo es tener una
métrica reproducible, barata y auditable para la puerta 1 (SlopBench-CL) y la
puerta 5 (cero Unicode invisible) de la evaluación de Cadencia-CL.

El índice combina cuatro componentes acotados:

``lexico``      IA-ismos léxicos y sintácticos (catálogo ponderado), por cada 100 palabras.
``estructura``  rayas parentéticas, rótulos en negrita, markdown en prosa, emojis, tríadas
                abstractas y abuso de conectores al inicio de oración.
``ritmo``       baja varianza en el largo de oraciones (*burstiness*), baja diversidad
                léxica (MATTR), párrafos de largo uniforme e inicios de párrafo repetidos.
``registro``    extranjerismos peninsulares, léxico de doblaje, voseo rioplatense y
                chilenismos de caricatura en prosa formal.

Escala: 0-100, menor es mejor. Con la calibración por defecto la prosa periodística
chilena escrita por personas queda típicamente entre 5 y 12, y la prosa típica de un
LLM entre 22 y 45 (o más, si el texto viene cargado de muletillas). Las constantes
viven en :class:`Calibracion` para poder reajustarlas contra el corpus real.

Uso como módulo::

    from cadencia_cl.slopbench import analizar_texto, evaluar_corpus
    r = analizar_texto(texto)
    r["slop_index"], r["unicode_invisible"]["total"]

Uso como CLI::

    python -m cadencia_cl.slopbench datos/eval/generaciones/modelo.jsonl --campo texto
"""

from __future__ import annotations

import argparse
import functools
import json
import math
import re
import statistics
import sys
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

VERSION = "slopbench-cl/0.1.0"

__all__ = [
    "CATALOGO_IA",
    "CATALOGO_REGISTRO",
    "VERSION",
    "Calibracion",
    "Patron",
    "analizar_texto",
    "detectar_unicode_invisible",
    "dividir_oraciones",
    "dividir_parrafos",
    "evaluar_corpus",
    "main",
    "mattr",
    "mtld",
    "plegar",
    "tokenizar",
]


# ---------------------------------------------------------------------------
# Calibración
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Calibracion:
    """Constantes del índice. Reajustables contra un corpus humano de referencia."""

    # Léxico: techo * (1 - exp(-densidad / escala)); densidad = peso por 100 palabras.
    lexico_techo: float = 50.0
    lexico_escala: float = 4.5
    # Multiplicador para aperturas en el primer párrafo y sermones en el último.
    bonus_posicion: float = 1.5

    # Estructura (cada sub-componente con su propio techo).
    rayas_umbral_100: float = 0.3  # rayas por 100 palabras toleradas
    rayas_rango_100: float = 1.2
    rayas_techo: float = 6.0
    negrita_rotulo_peso: float = 2.5
    titulo_md_peso: float = 2.0
    vineta_peso: float = 1.0
    emoji_peso: float = 1.5
    markdown_techo: float = 12.0
    triadas_umbral: float = 0.12  # tríadas abstractas por oración
    triadas_rango: float = 0.35
    triadas_techo: float = 6.0
    conectores_umbral: float = 0.12  # fracción de oraciones que parten con conector
    conectores_rango: float = 0.30
    conectores_techo: float = 8.0
    estructura_techo: float = 25.0

    # Ritmo.
    burstiness_objetivo: float = 0.75  # CV del largo de oración desde el que no se penaliza
    burstiness_rango: float = 0.50
    burstiness_techo: float = 12.0
    burstiness_prior: float = 0.55  # CV neutro hacia el que se encoge con pocas oraciones
    burstiness_prior_peso: float = 3.0
    mattr_ventana: int = 50
    mattr_objetivo: float = 0.80
    mattr_rango: float = 0.15
    mattr_techo: float = 6.0
    parrafos_minimos: int = 5
    parrafos_cv_objetivo: float = 0.35
    parrafos_cv_rango: float = 0.30
    parrafos_cv_techo: float = 3.0
    inicio_parrafo_techo: float = 5.0
    ritmo_techo: float = 22.0

    # Registro.
    registro_techo: float = 10.0
    registro_escala: float = 2.0

    # Puertas.
    umbral_slop: float = 15.0


CALIBRACION_DEFECTO = Calibracion()


# ---------------------------------------------------------------------------
# Normalización y segmentación
# ---------------------------------------------------------------------------


@functools.lru_cache(maxsize=8192)
def _plegar_caracter(c: str) -> str:
    bajo = c.lower()
    if len(bajo) != 1:
        bajo = c
    if bajo == "ñ":
        return bajo
    base = "".join(ch for ch in unicodedata.normalize("NFD", bajo) if not unicodedata.combining(ch))
    return base if len(base) == 1 else bajo


def plegar(texto: str) -> str:
    """Minúsculas sin tildes ni diéresis (conserva la ñ). Mantiene el largo 1:1."""
    return "".join(_plegar_caracter(c) for c in texto)


_ABREVIATURAS = frozenset(
    {
        "sr", "sra", "srta", "sres", "dr", "dra", "lic", "ing", "prof", "arq", "abg",
        "art", "arts", "inc", "etc", "ej", "av", "avda", "n", "nº", "num", "pag", "pags",
        "vol", "cap", "cia", "ltda", "s.a", "ee.uu", "uu", "a.c", "d.c", "min", "max",
        "aprox", "gral", "cnel", "tte", "sto", "sta", "depto", "dpto", "of", "tel", "km",
        "mr", "mrs", "vs", "fig", "op", "cit", "ibid", "p", "pp", "s", "ss", "u", "e.g",
    }
)

_RE_FIN_ORACION = re.compile(
    r"[.!?…]+[\"»”’)\]]*\s+(?=[¿¡\"«“(\[—–-]?\s*[A-ZÁÉÍÓÚÑÜ0-9])"
)
_RE_PALABRA = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*|\d+(?:[.,]\d+)*", re.UNICODE)


def dividir_parrafos(texto: str) -> list[str]:
    """Párrafos separados por línea en blanco; si no hay, cada línea no vacía es un párrafo."""
    texto = texto.strip()
    if not texto:
        return []
    if re.search(r"\n\s*\n", texto):
        partes = re.split(r"\n\s*\n", texto)
    else:
        partes = texto.split("\n")
    return [p.strip() for p in partes if p.strip()]


def dividir_oraciones(texto: str) -> list[str]:
    """Segmentador de oraciones para español periodístico, con manejo de abreviaturas."""
    oraciones: list[str] = []
    for linea in texto.split("\n"):
        linea = linea.strip()
        if not linea:
            continue
        inicio = 0
        for m in _RE_FIN_ORACION.finditer(linea):
            previo = linea[inicio : m.start()].rsplit(maxsplit=1)
            ultimo = previo[-1] if previo else ""
            if m.group().startswith("."):
                clave = plegar(ultimo).strip("(\"«“").rstrip(".")
                if clave in _ABREVIATURAS or (len(ultimo) == 1 and ultimo.isupper()):
                    continue
            fragmento = linea[inicio : m.end()].strip()
            if fragmento:
                oraciones.append(fragmento)
            inicio = m.end()
        resto = linea[inicio:].strip()
        if resto:
            oraciones.append(resto)
    return oraciones


def tokenizar(texto: str) -> list[str]:
    """Palabras y números en minúsculas (con tildes)."""
    return [t.lower() for t in _RE_PALABRA.findall(texto)]


# ---------------------------------------------------------------------------
# Diversidad léxica
# ---------------------------------------------------------------------------


def mattr(tokens: Sequence[str], ventana: int = 50) -> float:
    """Moving-Average Type-Token Ratio (Covington y McFall, 2010)."""
    n = len(tokens)
    if n == 0:
        return 0.0
    if n <= ventana:
        return len(set(tokens)) / n
    conteo = Counter(tokens[:ventana])
    suma = len(conteo) / ventana
    for i in range(ventana, n):
        saliente = tokens[i - ventana]
        conteo[saliente] -= 1
        if conteo[saliente] == 0:
            del conteo[saliente]
        conteo[tokens[i]] += 1
        suma += len(conteo) / ventana
    return suma / (n - ventana + 1)


def _mtld_pasada(tokens: Sequence[str], umbral: float) -> float:
    factores = 0.0
    tipos: set[str] = set()
    cuenta = 0
    for t in tokens:
        cuenta += 1
        tipos.add(t)
        if len(tipos) / cuenta <= umbral:
            factores += 1
            tipos.clear()
            cuenta = 0
    if cuenta > 0:
        ttr = len(tipos) / cuenta
        factores += (1 - ttr) / (1 - umbral) if ttr < 1 else 0.0
    return len(tokens) / factores if factores > 0 else float(len(tokens))


def mtld(tokens: Sequence[str], umbral: float = 0.72) -> float:
    """Measure of Textual Lexical Diversity (McCarthy y Jarvis, 2010), bidireccional."""
    if not tokens:
        return 0.0
    return (_mtld_pasada(tokens, umbral) + _mtld_pasada(list(reversed(tokens)), umbral)) / 2


# ---------------------------------------------------------------------------
# Unicode invisible (puerta de tolerancia cero)
# ---------------------------------------------------------------------------

_INVISIBLES: dict[int, tuple[str, str]] = {
    0x200B: ("ZWSP", "ancho_cero"),
    0x200C: ("ZWNJ", "ancho_cero"),
    0x200D: ("ZWJ", "ancho_cero"),
    0x2060: ("WJ", "ancho_cero"),
    0xFEFF: ("BOM", "ancho_cero"),
    0x180E: ("MVS", "ancho_cero"),
    0x034F: ("CGJ", "ancho_cero"),
    0x2061: ("FUNCTION APPLICATION", "ancho_cero"),
    0x2062: ("INVISIBLE TIMES", "ancho_cero"),
    0x2063: ("INVISIBLE SEPARATOR", "ancho_cero"),
    0x2064: ("INVISIBLE PLUS", "ancho_cero"),
    0x00AD: ("SHY", "guion_blando"),
    0x200E: ("LRM", "direccional"),
    0x200F: ("RLM", "direccional"),
    0x061C: ("ALM", "direccional"),
    0x202A: ("LRE", "direccional"),
    0x202B: ("RLE", "direccional"),
    0x202C: ("PDF", "direccional"),
    0x202D: ("LRO", "direccional"),
    0x202E: ("RLO", "direccional"),
    0x2066: ("LRI", "direccional"),
    0x2067: ("RLI", "direccional"),
    0x2068: ("FSI", "direccional"),
    0x2069: ("PDI", "direccional"),
    0x00A0: ("NBSP", "espacio_no_estandar"),
    0x202F: ("NNBSP", "espacio_no_estandar"),
    0x205F: ("MMSP", "espacio_no_estandar"),
    0x3000: ("IDSP", "espacio_no_estandar"),
    0x1680: ("OGHAM SPACE", "espacio_no_estandar"),
    0x2028: ("LSEP", "separador"),
    0x2029: ("PSEP", "separador"),
    0x115F: ("HANGUL CHOSEONG FILLER", "relleno"),
    0x1160: ("HANGUL JUNGSEONG FILLER", "relleno"),
    0x3164: ("HANGUL FILLER", "relleno"),
    0xFFA0: ("HALFWIDTH HANGUL FILLER", "relleno"),
}
for _cp in range(0x2000, 0x200B):
    _INVISIBLES[_cp] = (unicodedata.name(chr(_cp), f"U+{_cp:04X}"), "espacio_no_estandar")
for _i, _cp in enumerate(range(0xFE00, 0xFE10), start=1):
    _INVISIBLES[_cp] = (f"VS{_i}", "selector_variacion")
for _i, _cp in enumerate(range(0xE0100, 0xE01F0), start=17):
    _INVISIBLES[_cp] = (f"VS{_i}", "selector_variacion")
for _cp in range(0xE0000, 0xE0080):
    _INVISIBLES[_cp] = (f"TAG U+{_cp:05X}", "etiqueta")

_CONTROLES_PERMITIDOS = frozenset("\n\r\t")


def _clasificar_invisible(c: str) -> tuple[str, str] | None:
    cp = ord(c)
    if cp in _INVISIBLES:
        return _INVISIBLES[cp]
    if c in _CONTROLES_PERMITIDOS or c == " ":
        return None
    cat = unicodedata.category(c)
    if cat == "Cf":
        return (unicodedata.name(c, f"U+{cp:04X}"), "formato")
    if cat == "Cc":
        return (f"CTRL U+{cp:04X}", "control")
    if cat == "Zs":
        return (unicodedata.name(c, f"U+{cp:04X}"), "espacio_no_estandar")
    if cat == "Co":
        return (f"PUA U+{cp:04X}", "uso_privado")
    return None


def detectar_unicode_invisible(texto: str, max_posiciones: int | None = None) -> dict[str, Any]:
    """Cuenta y ubica cada carácter invisible o espacio no estándar.

    Las posiciones son índices sobre ``texto`` tal como llega (sin normalizar), con
    línea y columna 1-indexadas.
    """
    total = 0
    por_tipo: Counter[str] = Counter()
    por_sigla: Counter[str] = Counter()
    posiciones: list[dict[str, Any]] = []
    linea, columna = 1, 0
    for i, c in enumerate(texto):
        if c == "\n":
            linea, columna = linea + 1, 0
            continue
        columna += 1
        clase = _clasificar_invisible(c)
        if clase is None:
            continue
        sigla, tipo = clase
        total += 1
        por_tipo[tipo] += 1
        por_sigla[sigla] += 1
        if max_posiciones is None or len(posiciones) < max_posiciones:
            posiciones.append(
                {
                    "indice": i,
                    "linea": linea,
                    "columna": columna,
                    "codepoint": f"U+{ord(c):04X}",
                    "sigla": sigla,
                    "tipo": tipo,
                }
            )
    return {
        "total": total,
        "por_tipo": dict(por_tipo),
        "por_sigla": dict(por_sigla),
        "posiciones": posiciones,
    }


# ---------------------------------------------------------------------------
# Catálogos
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Patron:
    """Una entrada del catálogo.

    ``regex`` se aplica sobre el texto plegado (minúsculas, sin tildes) salvo que
    ``plegado`` sea ``False``, en cuyo caso se aplica sobre el texto en minúsculas
    con tildes (necesario para distinguir, por ejemplo, *sabés* de *sabes*).
    """

    id: str
    categoria: str
    peso: float
    regex: str
    descripcion: str
    plegado: bool = True


def _p(id_: str, cat: str, peso: float, regex: str, desc: str, plegado: bool = True) -> Patron:
    return Patron(id_, cat, peso, regex, desc, plegado)


_SOLO = r"(?:solo|solamente|simplemente|unicamente|tan solo|meramente|nada mas)"
_SER = r"(?:es|son|fue|fueron|era|eran|sera|seran)"
_NO_FIN = r"[^.;!?\n]"

CATALOGO_IA: tuple[Patron, ...] = (
    # --- Contraste negado: el tic sintáctico más reconocible ------------------
    _p("no_es_solo_sino", "contraste_negado", 3.0,
       rf"\bno (?:se trata|{_SER}) {_SOLO}\b{_NO_FIN}{{1,90}}?\bsino\b",
       "«no se trata solo de X, sino de Y»"),
    _p("no_es_solo_es", "contraste_negado", 3.0,
       rf"\bno {_SER} {_SOLO}\b{_NO_FIN}{{1,90}}?[,;:—–]\s*{_SER}\b",
       "«no es solo X, es Y»"),
    _p("no_se_trata_de_se_trata", "contraste_negado", 3.0,
       rf"\bno (?:se trata|es cuestion) de {_NO_FIN}{{1,90}}?[.;,:—–]\s*(?:se trata|es cuestion) de\b",
       "«no se trata de X. Se trata de Y»"),
    _p("no_es_x_punto_es_y", "contraste_negado", 2.0,
       rf"\bno {_SER} {_NO_FIN}{{1,50}}?\.\s+{_SER} {_NO_FIN}{{1,60}}?\.",
       "«No es X. Es Y.» en oraciones cortas"),
    _p("no_lujo_necesidad", "contraste_negado", 3.0,
       rf"\bno {_SER} (?:un|una) (?:lujo|opcion|moda|capricho|accesorio){_NO_FIN}{{0,40}}?{_SER} (?:una|un) (?:necesidad|obligacion|urgencia|imperativo)",
       "«no es un lujo, es una necesidad»"),
    _p("mas_que_un_es_un", "contraste_negado", 2.0,
       rf"\bmas que (?:un|una|el|la) {_NO_FIN}{{1,60}}?,\s*{_SER} (?:un|una|el|la)\b",
       "«más que un X, es un Y»"),
    _p("no_solo_sino_tambien", "contraste_negado", 1.0,
       rf"\bno solo\b{_NO_FIN}{{1,120}}?\bsino (?:tambien|ademas)\b",
       "«no solo X, sino también Y» (frecuente también en humanos: peso bajo)"),
    _p("lejos_de_ser", "contraste_negado", 1.5, r"\blejos de ser\b", "«lejos de ser»"),
    _p("la_pregunta_no_es", "contraste_negado", 2.0,
       r"\bla (?:verdadera )?(?:pregunta|cuestion|clave) no es (?:si|que|como|cuanto)\b",
       "«la pregunta no es si…, sino…»"),
    _p("no_es_casualidad", "contraste_negado", 1.5,
       r"\bno es (?:casualidad|coincidencia|un secreto|ningun secreto) que\b", "«no es casualidad que»"),

    # --- Aperturas infladas ----------------------------------------------------
    _p("en_un_mundo", "apertura_inflada", 3.0,
       r"\ben un mundo (?:cada vez mas|en constante|donde|en el que|globalizado|interconectado|cambiante|hiperconectado|que cambia)",
       "«en un mundo cada vez más…»"),
    _p("en_la_era", "apertura_inflada", 2.5,
       r"\ben (?:la|esta) (?:era|epoca) (?:digital|actual|moderna|de la informacion|de la inteligencia artificial|tecnologica)\b",
       "«en la era digital»"),
    _p("en_la_actualidad", "apertura_inflada", 1.5, r"\ben la actualidad\b", "«en la actualidad»"),
    _p("hoy_en_dia", "apertura_inflada", 1.5, r"\bhoy (?:en )?dia\b", "«hoy en día»"),
    _p("panorama_dinamico", "apertura_inflada", 3.0,
       r"\ben (?:el|un|este) (?:dinamico|vertiginoso|complejo|cambiante|competitivo|actual) (?:mundo|panorama|escenario|entorno|contexto|paisaje)\b",
       "«en el dinámico panorama actual»"),
    _p("hemos_sido_testigos", "apertura_inflada", 2.0,
       r"\b(?:hemos sido testigos|hemos presenciado|somos testigos)\b", "«hemos sido testigos»"),
    _p("tiempos_inmemoriales", "apertura_inflada", 2.0,
       r"\b(?:desde tiempos inmemoriales|desde los albores|a lo largo de la historia de la humanidad)\b",
       "«desde tiempos inmemoriales»"),
    _p("imagina_un_mundo", "apertura_inflada", 2.5,
       r"\bimagin(?:a|e|emos|ate)(?: por un momento)? (?:un|una) (?:mundo|ciudad|pais|futuro|sociedad)\b",
       "«imagina un mundo…»"),
    _p("vivimos_en", "apertura_inflada", 2.0,
       r"\bvivimos (?:en )?(?:un mundo|una epoca|tiempos|una era)\b", "«vivimos en tiempos…»"),
    _p("en_los_ultimos_anos_transformado", "apertura_inflada", 1.5,
       r"\ben (?:los ultimos|las ultimas) (?:anos|decadas),? (?:el|la|los|las) [a-zñ ]{1,40}?(?:ha|han) (?:experimentado|transformado|evolucionado)",
       "«en los últimos años X ha experimentado…»"),

    # --- Muletillas de relleno -------------------------------------------------
    _p("cabe_destacar", "muletilla", 2.0,
       r"\bcabe (?:destacar|senalar|mencionar|resaltar|recalcar|subrayar|precisar)\b", "«cabe destacar»"),
    _p("es_importante_senalar", "muletilla", 2.5,
       r"\bes (?:importante|fundamental|crucial|esencial|clave|necesario|vital|relevante|imprescindible) (?:destacar|senalar|mencionar|tener en cuenta|recordar|considerar|subrayar|reconocer|entender|comprender|resaltar|notar|enfatizar)\b",
       "«es importante señalar»"),
    _p("resulta_fundamental", "muletilla", 2.0,
       r"\bresulta (?:fundamental|crucial|esencial|clave|imprescindible|vital|indispensable)\b",
       "«resulta fundamental»"),
    _p("vale_la_pena_destacar", "muletilla", 2.0,
       r"\bvale la pena (?:destacar|mencionar|senalar|resaltar|recordar)\b", "«vale la pena destacar»"),
    _p("sin_lugar_a_dudas", "muletilla", 1.5,
       r"\b(?:sin lugar a (?:dudas|duda)|sin duda alguna|no cabe (?:la menor )?duda(?: de)? que)\b",
       "«sin lugar a dudas»"),
    _p("es_innegable", "muletilla", 1.5, r"\bes (?:innegable|indudable|indiscutible) que\b", "«es innegable que»"),
    _p("en_definitiva", "muletilla", 1.0, r"\ben definitiva\b", "«en definitiva»"),
    _p("en_conclusion", "muletilla", 1.5,
       r"(?:^|[.\n]\s*)(?:en conclusion|en resumen|en sintesis|para concluir|para finalizar|a modo de cierre|en suma)\b",
       "«en conclusión» al inicio de oración"),
    _p("papel_crucial", "muletilla", 2.0,
       r"\b(?:un|el|su) (?:papel|rol) (?:crucial|fundamental|clave|vital|esencial|preponderante|protagonico|determinante|central|primordial)\b",
       "«un papel crucial»"),
    _p("juega_un_papel", "muletilla", 2.0,
       r"\b(?:juega|juegan|jugara|desempena|desempenan|cumple|cumplen) un (?:papel|rol)\b", "«juega un papel»"),
    _p("en_este_contexto", "muletilla", 0.75,
       r"\ben (?:este|ese|dicho) (?:contexto|sentido|marco|escenario)\b", "«en este contexto»"),
    _p("mas_alla_de", "muletilla", 0.5, r"\bmas alla de\b", "«más allá de» (muy común: peso bajo)"),
    _p("dicho_esto", "muletilla", 1.5, r"\b(?:dicho esto|dicho lo anterior|con esto en mente)\b", "«dicho esto»"),
    _p("en_ultima_instancia", "muletilla", 1.0, r"\ben ultima instancia\b", "«en última instancia»"),
    _p("de_manera_integral", "muletilla", 1.5,
       r"\bde (?:manera|forma|modo) (?:significativa|integral|holistica|efectiva|eficaz|sostenible|exponencial|transversal|estrategica)\b",
       "«de manera significativa/integral»"),
    _p("enfoque_integral", "muletilla", 2.0,
       r"\b(?:enfoque|mirada|vision|abordaje) (?:integral|holistico|holistica|multidimensional|multifacetico|sistemico|360)\b",
       "«enfoque integral/holístico»"),
    _p("a_medida_que_avanzamos", "muletilla", 2.0,
       r"\ba medida que (?:avanzamos|nos adentramos|el mundo avanza|la sociedad avanza)\b", "«a medida que avanzamos»"),
    _p("de_cara_al_futuro", "muletilla", 1.5,
       r"\b(?:de cara al futuro|mirando (?:hacia )?(?:el|al) futuro|hacia el futuro,)\b", "«de cara al futuro»"),
    _p("amplia_gama", "muletilla", 1.5,
       r"\b(?:una amplia (?:gama|variedad|serie) de|un amplio (?:abanico|espectro) de|un sinfin de|una miriada de|un sinnumero de)\b",
       "«una amplia gama de»"),
    _p("la_clave_esta_en", "muletilla", 2.0,
       r"\bla clave (?:esta|reside|radica|se encuentra) en\b", "«la clave está en»"),
    _p("es_crucial", "muletilla", 1.0, r"\b(?:es|son|resulta|resultan) (?:crucial|cruciales)\b", "«es crucial»"),
    _p("pone_de_manifiesto", "muletilla", 1.0,
       r"\b(?:pone|ponen|puso|pusieron) de (?:manifiesto|relieve)\b", "«pone de manifiesto»"),
    _p("aprovechar_al_maximo", "muletilla", 2.0,
       r"\b(?:aprovechar|aprovechando|aprovecha) (?:al maximo|el poder|todo el potencial)\b", "«aprovechar al máximo»"),
    _p("todo_su_potencial", "muletilla", 1.5,
       r"\b(?:todo )?su (?:verdadero |pleno |maximo )?potencial\b", "«todo su potencial»"),

    # --- Léxico de LLM (metáforas gastadas) -------------------------------------
    _p("tapiz", "lexico_ia", 3.0, r"\btapi(?:z|ces)\b", "«tapiz»"),
    _p("tejer", "lexico_ia", 2.5,
       r"\b(?:tej(?:e|en|er|io|ieron|iendo)|entretej\w*)\b", "«tejer / entretejer» como metáfora"),
    _p("navegar_complejidades", "lexico_ia", 3.0,
       r"\bnaveg(?:ar|ando|amos|a|an)(?: por| en)? (?:las|los|este|esta|un|una|estas|estos)? ?(?:complejidades|desafios|aguas|incertidumbres?|panorama|retos|laberinto|complejo mundo|mares)\b",
       "«navegar las complejidades»"),
    _p("complejidades", "lexico_ia", 1.5, r"\bcomplejidades\b", "«complejidades»"),
    _p("paisaje_abstracto", "lexico_ia", 2.5,
       r"\bpaisaje (?:digital|politico|economico|mediatico|actual|tecnologico|empresarial|educativo|laboral|social|cultural|regulatorio|financiero)\b",
       "«paisaje digital/político»"),
    _p("ecosistema_abstracto", "lexico_ia", 2.0,
       r"\becosistema (?:digital|emprendedor|de innovacion|empresarial|tecnologico|educativo|financiero|de startups|productivo|mediatico|de salud)\b",
       "«ecosistema digital/emprendedor»"),
    _p("faro", "lexico_ia", 3.0,
       r"\b(?:un |el |como )faro (?:de|que)\b|\bfaro de (?:esperanza|luz|progreso)\b", "«faro de esperanza»"),
    _p("piedra_angular", "lexico_ia", 2.5, r"\bpiedras? angulare?s?\b", "«piedra angular»"),
    _p("catalizador", "lexico_ia", 2.0, r"\bcatalizador(?:a|es|as)?\b", "«catalizador»"),
    _p("testimonio_de", "lexico_ia", 2.5,
       r"\b(?:es|son|constituye|constituyen|se erige como|sirve como|queda como) (?:un |el )?(?:fiel |claro |vivo |poderoso |verdadero )?testimonio (?:de|del)\b",
       "«es un testimonio de»"),
    _p("viaje_metafora", "lexico_ia", 2.0,
       r"\b(?:un|este|el|nuestro) (?:viaje|recorrido|camino) (?:hacia|de transformacion|de descubrimiento|de autodescubrimiento|de crecimiento|apasionante|fascinante)\b",
       "«un viaje hacia…»"),
    _p("sumergirse", "lexico_ia", 2.0,
       r"\b(?:sumerg(?:irse|irnos|ete|amonos|imonos)|adentr(?:arnos|emonos|arse|ate) en|profundicemos)\b",
       "«sumergirnos / adentrémonos»"),
    _p("desbloquear", "lexico_ia", 2.5,
       r"\b(?:desbloque(?:ar|a|an|ando)|liberar (?:el|todo|su) (?:su )?potencial)\b", "«desbloquear el potencial»"),
    _p("constante_evolucion", "lexico_ia", 2.0,
       r"\b(?:en|de) constante (?:evolucion|cambio|transformacion)\b|\bsiempre cambiante\b", "«en constante evolución»"),
    _p("transformador", "lexico_ia", 1.5, r"\btransformador(?:a|es|as)\b", "«transformador»"),
    _p("revolucionar", "lexico_ia", 1.0, r"\brevolucion(?:ar|ario|aria|arios|arias|ando|a la forma)\b", "«revolucionar»"),
    _p("vibrante", "lexico_ia", 2.0, r"\bvibrantes?\b", "«vibrante»"),
    _p("fascinante", "lexico_ia", 1.5, r"\bfascinantes?\b", "«fascinante»"),
    _p("meticuloso", "lexico_ia", 2.0, r"\bmeticulos(?:o|a|os|as|amente)\b", "«meticuloso»"),
    _p("intrincado", "lexico_ia", 2.0, r"\bintrincad(?:o|a|os|as)\b", "«intrincado»"),
    _p("matizado", "lexico_ia", 1.5, r"\bmatizad(?:o|a|os|as)\b", "«matizado»"),
    _p("resiliencia", "lexico_ia", 1.25, r"\bresilien(?:cia|te|tes)\b", "«resiliencia»"),
    _p("holistico", "lexico_ia", 2.0, r"\bholistic(?:o|a|os|as)\b", "«holístico»"),
    _p("multifacetico", "lexico_ia", 2.0, r"\bmultifacetic(?:o|a|os|as)\b", "«multifacético»"),
    _p("sinergia", "lexico_ia", 2.0, r"\bsinergias?\b", "«sinergia»"),
    _p("empoderar", "lexico_ia", 1.5, r"\bempoder(?:ar|amiento|a|an|ado|ada|ados|adas)\b", "«empoderar»"),
    _p("potenciar", "lexico_ia", 1.0, r"\bpotenci(?:ar|a|an|ando)\b", "«potenciar»"),
    _p("robusto", "lexico_ia", 1.5, r"\brobust(?:o|a|os|as)\b", "«robusto»"),
    _p("delicado_equilibrio", "lexico_ia", 2.0,
       r"\b(?:delicado|fragil|perfecto|justo) equilibrio\b|\bequilibrio (?:delicado|perfecto)\b", "«delicado equilibrio»"),
    _p("huella_imborrable", "lexico_ia", 2.0,
       r"\bhuella (?:imborrable|indeleble|profunda|duradera)\b", "«huella imborrable»"),
    _p("elevar_experiencia", "lexico_ia", 2.0,
       r"\belev(?:ar|a|an|ando) (?:la|el|tu|su|nuestra|nuestro) (?:experiencia|nivel|estandar|calidad)\b",
       "«elevar la experiencia»"),
    _p("el_poder_de", "lexico_ia", 1.5, r"\bel (?:verdadero )?poder (?:de|del) (?:la|el|los|las)\b", "«el poder de la…»"),
    _p("mosaico_crisol", "lexico_ia", 2.0, r"\b(?:un|el) (?:mosaico|crisol|caleidoscopio)\b", "«un mosaico/crisol»"),
    _p("mundo_de_posibilidades", "lexico_ia", 2.5,
       r"\bun (?:mundo|universo|abanico) de (?:posibilidades|oportunidades)\b", "«un mundo de posibilidades»"),
    _p("en_el_corazon_de", "lexico_ia", 1.5, r"\ben el corazon (?:de|del)\b", "«en el corazón de»"),
    _p("pasos_agigantados", "lexico_ia", 1.5, r"\ba pasos agigantados\b", "«a pasos agigantados»"),
    _p("abrir_puertas", "lexico_ia", 1.5,
       r"\babr(?:e|en|ir|ira|iendo) (?:la puerta|las puertas|nuevas puertas|un abanico|nuevos horizontes)\b",
       "«abre nuevas puertas»"),
    _p("futuro_prometedor", "lexico_ia", 2.5,
       r"\bun futuro (?:mas )?(?:justo|sostenible|brillante|prometedor|inclusivo|equitativo|esperanzador|mejor para todos)\b",
       "«un futuro más justo y sostenible»"),
    _p("sin_precedentes", "lexico_ia", 1.0, r"\bsin precedentes\b", "«sin precedentes»"),
    _p("innovador", "lexico_ia", 1.0, r"\binnovador(?:a|es|as)\b", "«innovador»"),
    _p("en_aras_de", "lexico_ia", 1.0, r"\ben aras de\b", "«en aras de»"),

    # --- Metadiscurso y voz de chatbot -----------------------------------------
    _p("en_este_articulo", "metadiscurso", 3.0,
       r"\ben (?:este|el presente|esta) (?:articulo|ensayo|texto|post|entrada|columna|informe|nota),? (?:exploraremos|analizaremos|veremos|abordaremos|revisaremos|examinaremos|te contamos|descubriremos)\b",
       "«en este artículo exploraremos»"),
    _p("a_continuacion", "metadiscurso", 2.5,
       r"\ba continuacion,? (?:exploraremos|analizaremos|veremos|te presentamos|se presentan|revisaremos|detallamos|te explicamos)\b",
       "«a continuación exploraremos»"),
    _p("exploremos", "metadiscurso", 2.0, r"\b(?:exploremos|analicemos|veamos) (?:juntos|en detalle|a fondo)\b",
       "«exploremos juntos»"),
    _p("voz_chatbot", "voz_chatbot", 4.0,
       r"(?:¡?\bclaro(?: que si)?[!,]|\bpor supuesto[!,]|¡(?:excelente|buena|gran) pregunta|\bespero que (?:esto|este|esta|estas|estos|la|el)(?: [a-zñ]+)? (?:te|le|les) (?:sea|sirva|ayude|resulte)|\bsi (?:tienes|tiene|tienen) (?:alguna|mas|otra) (?:pregunta|duda|consulta)|\bno dudes en\b|\bcomo (?:modelo de lenguaje|una ia|inteligencia artificial)\b|\baqui (?:tienes|te dejo|esta (?:el|la|tu|una|un)\b))",
       "voz de asistente: «¡Claro!», «Espero que esto te sirva», «Aquí tienes»"),

    # --- Pregunta retórica autorrespondida -------------------------------------
    _p("pregunta_retorica", "pregunta_retorica", 2.5,
       r"¿(?:y )?(?:el resultado|la respuesta|la clave|el problema|la razon|el motivo|la conclusion|el secreto|lo mejor|lo peor|por que importa|que significa esto|y ahora que|que hay detras|cual es la clave|como lo logro|lo mas interesante)\?",
       "«¿El resultado?»"),

    # --- Cierre sermón / moraleja ----------------------------------------------
    _p("solo_asi_podremos", "cierre_sermon", 3.0,
       r"\b(?:solo|unicamente) (?:asi|entonces|de esta manera|de esta forma|de ese modo) (?:podremos|lograremos|sera posible|construiremos|avanzaremos)\b",
       "«solo así podremos…»"),
    _p("futuro_depende", "cierre_sermon", 3.0,
       rf"\bel futuro (?:de|del) {_NO_FIN}{{1,50}}?(?:depende|esta en (?:nuestras|sus|tus) manos)\b",
       "«el futuro de X depende de…»"),
    _p("en_nuestras_manos", "cierre_sermon", 2.5, r"\besta en (?:nuestras|sus|tus|vuestras) manos\b",
       "«está en nuestras manos»"),
    _p("juntos_podemos", "cierre_sermon", 3.0,
       r"\b(?:juntos|juntas|unidos),? (?:podemos|podremos|construiremos|lograremos|haremos)\b", "«juntos podemos»"),
    _p("es_hora_de", "cierre_sermon", 2.0, r"\bes (?:hora|momento) de (?:actuar|pasar a la accion|que (?:todos|nos))\b",
       "«es hora de actuar»"),
    _p("camino_largo_pero", "cierre_sermon", 2.5,
       r"\bel (?:camino|desafio|reto) (?:es|sera|no sera) (?:largo|complejo|arduo|facil)[^.\n]{0,40}?,? pero\b",
       "«el camino es largo, pero…»"),
    _p("nunca_tan_importante", "cierre_sermon", 2.5,
       r"\b(?:nunca|jamas) (?:ha sido|habia sido|fue) (?:tan|mas) (?:importante|urgente|relevante|necesario|crucial)\b",
       "«nunca ha sido tan importante»"),
    _p("al_final_del_dia", "cierre_sermon", 1.5, r"\bal final del dia\b", "«al final del día»"),
    _p("recordemos_que", "cierre_sermon", 1.5, r"\b(?:recordemos|no olvidemos) que\b", "«recordemos que»"),
    _p("todos_tenemos_rol", "cierre_sermon", 2.0,
       r"\btodos (?:tenemos|jugamos|cumplimos) un (?:papel|rol)\b", "«todos tenemos un rol»"),
)

CATALOGO_REGISTRO: tuple[Patron, ...] = (
    # Peninsular
    _p("vosotros", "peninsular", 2.0, r"\b(?:vosotros|vosotras|vuestro|vuestra|vuestros|vuestras|os)\b", "vosotros / os"),
    _p("verbos_vosotros", "peninsular", 2.0,
       r"\b(?:habeis|teneis|sois|estais|podeis|quereis|sabeis|haceis|vais|decis|veis|seais|hagais|tengais)\b",
       "conjugación de vosotros"),
    _p("lexico_peninsular", "peninsular", 1.5,
       r"\b(?:ordenador(?:es)?|movil(?:es)?|coche(?:s)?|zumo(?:s)?|patatas?|gafas|chaval(?:es)?|guay|mola|vale,|tio,|gilipollas|cabrear|currar|curro|piso compartido|aparcar|aparcamiento|frigorifico|grifo|melocoton(?:es)?|judias)\b",
       "léxico peninsular (ordenador, móvil, coche, zumo…)"),
    _p("coger", "peninsular", 1.5, r"\bcog(?:er|io|e|en|i|ieron|iendo)\b", "«coger» (evitado en Chile)"),
    # Doblaje / neutro mexicano
    _p("lexico_doblaje", "doblaje_neutro", 1.5,
       r"\b(?:platicar|platica|ahorita|computadora(?:s)?|carro(?:s)? (?:nuevo|propio|particular)|chamba|chido|mesero(?:s)?|frijoles|cacahuates?|palomitas de maiz|rentar|renta (?:de|un) (?:auto|departamento|casa)|alberca|recamara|elevador|lentes de sol oscuros|boletos? de avion)\b",
       "léxico de doblaje / neutro mexicano (platicar, computadora, mesero…)"),
    _p("calco_ingles", "doblaje_neutro", 1.0,
       r"\b(?:aplicar (?:para|a) (?:un|una|el|la) (?:trabajo|puesto|beca)|hacer sentido|tomar lugar|en una base diaria|soportar (?:la|el) (?:formato|archivo))\b",
       "calcos del inglés (hace sentido, toma lugar)"),
    # Voseo rioplatense
    _p("voseo_rioplatense", "voseo_rioplatense", 2.0,
       r"\b(?:tenés|podés|sabés|querés|hacés|decís|sentís|venís|vos sos|sos un|sos una|mirá|fijate|che)\b",
       "voseo rioplatense", plegado=False),
    # Caricatura chilena en prosa formal
    _p("caricatura_chilena", "caricatura_chilena", 1.5,
       r"\b(?:cachai|cachay|po|sipo|nopo|weon|weona|hueon|huevon|wea|weas|la raja|altiro|bacan|cuatico|pucha|queris|sabis|podis|estai|eris)\b",
       "chilenismos de caricatura (cachai, po, weón…)"),
)

# Señales positivas: no restan puntos, se informan como anclaje de registro chileno.
_ANCLAS_CHILENAS = re.compile(
    r"\b(?:computador(?:es)?|celular(?:es)?|auto(?:s|movil)?|arriendo|arrendar|micro(?:s)?|liceo(?:s)?|comuna(?:s|l|les)?|municipio|municipalidad|alcalde(?:sa)?|seremi|carabineros|fonasa|isapres?|afp|uf|pymes?|diputad[oa]s?|senador(?:a|es)?|gobierno regional|gobernador(?:a)? regional|consultorio|cesfam|sename|mejor nina?ez|minvu|subsidio|metro de santiago|red movilidad|transantiago|tag|autopista|boleta|rut|sii|contraloria|tribunal constitucional|congreso|la moneda|region (?:de|del|metropolitana))\b"
)

_CONECTORES_INICIALES = re.compile(
    r"^(?:[¿¡\"«“(]\s*)?(?:ademas|asimismo|por otro lado|por otra parte|sin embargo|no obstante|en este sentido|en este contexto|por lo tanto|por ende|en conclusion|en resumen|en sintesis|finalmente|por ultimo|en primer lugar|en segundo lugar|en tercer lugar|de hecho|cabe destacar|es decir|en definitiva|en otras palabras|dicho esto|igualmente|del mismo modo|de igual manera|de igual forma|a su vez|en consecuencia|por consiguiente|al mismo tiempo|en ultima instancia|en suma|en paralelo|paralelamente|adicionalmente)\b"
)

_SUFIJO_ABSTRACTO = (
    r"[a-zñ]{2,}(?:cion|ciones|sion|siones|dad|dades|tad|tades|ncia|ncias|miento|mientos|ismo|eza|ura|"
    r"ble|bles|iva|ivo|ivas|ivos|al|ales|ente|entes|ante|antes|osa|oso|osas|osos|ica|ico|icas|icos)"
)
_DET = r"(?:(?:la|el|los|las|su|sus|una|un|mayor|mas|mejor) )?"
_RE_TRIADA_ABSTRACTA = re.compile(
    rf"\b{_DET}{_SUFIJO_ABSTRACTO},\s+{_DET}{_SUFIJO_ABSTRACTO},?\s+(?:y|e)\s+{_DET}{_SUFIJO_ABSTRACTO}\b"
)
_RE_TRIADA_GENERAL = re.compile(r"\b[a-zñ]+,\s+[a-zñ]+,?\s+(?:y|e)\s+[a-zñ]+\b")

_RE_NEGRITA_ROTULO = re.compile(r"\*\*[^*\n]{1,80}?\*\*\s*:|\*\*[^*\n]{1,80}?:\*\*|__[^_\n]{1,80}?__\s*:")
_RE_TITULO_MD = re.compile(r"^\s{0,3}#{1,6}\s+\S", re.MULTILINE)
_RE_VINETA = re.compile(r"^\s*(?:[-*•▪◦]|\d{1,2}[.)])\s+\S", re.MULTILINE)
_RE_RAYA = re.compile(r"—|\s–\s")
_RE_EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U0001F000-\U0001F2FF☀-➿⬀-⯿←-⇿✅✔✨]"
)

_COMPILADOS_IA: tuple[tuple[Patron, re.Pattern[str]], ...] = tuple(
    (p, re.compile(p.regex, re.MULTILINE)) for p in CATALOGO_IA
)
_COMPILADOS_REGISTRO: tuple[tuple[Patron, re.Pattern[str]], ...] = tuple(
    (p, re.compile(p.regex, re.MULTILINE)) for p in CATALOGO_REGISTRO
)


# ---------------------------------------------------------------------------
# Análisis
# ---------------------------------------------------------------------------


def _rampa(valor: float, origen: float, rango: float, techo: float, *, creciente: bool = True) -> float:
    """Penalización lineal acotada en [0, techo]."""
    if rango <= 0:
        return 0.0
    x = (valor - origen) / rango if creciente else (origen - valor) / rango
    return techo * min(1.0, max(0.0, x))


def _saturar(densidad: float, techo: float, escala: float) -> float:
    return techo * (1.0 - math.exp(-max(0.0, densidad) / escala))


def _fragmento(texto: str, inicio: int, fin: int, margen: int = 0) -> str:
    return texto[max(0, inicio - margen) : min(len(texto), fin + margen)].strip()


def _buscar(
    compilados: Iterable[tuple[Patron, re.Pattern[str]]],
    original: str,
    plegado: str,
    minusculas: str,
) -> list[tuple[Patron, re.Match[str]]]:
    hallazgos: list[tuple[Patron, re.Match[str]]] = []
    for patron, rx in compilados:
        objetivo = plegado if patron.plegado else minusculas
        hallazgos.extend((patron, m) for m in rx.finditer(objetivo))
    return hallazgos


_ARTICULOS = frozenset({"el", "la", "los", "las", "un", "una", "unos", "unas", "lo", "al", "del", "y", "e", "o"})


def _primera_palabra_plena(parrafo: str) -> str | None:
    """Primera palabra del párrafo saltando artículos (que en español inician casi todo)."""
    for token in tokenizar(plegar(parrafo))[:4]:
        if token not in _ARTICULOS:
            return token
    return None


def _ritmo(
    oraciones: list[str], parrafos: list[str], tokens: list[str], cal: Calibracion
) -> tuple[float, dict[str, Any]]:
    largos = [len(tokenizar(o)) for o in oraciones]
    largos = [x for x in largos if x > 0]
    n = len(largos)
    media = statistics.fmean(largos) if largos else 0.0
    desv = statistics.pstdev(largos) if n > 1 else 0.0
    cv = desv / media if media > 0 else 0.0
    # Encogimiento bayesiano hacia un CV neutro cuando hay pocas oraciones.
    k = cal.burstiness_prior_peso
    cv_efectivo = (n * cv + k * cal.burstiness_prior) / (n + k) if n else cal.burstiness_prior
    pen_burst = _rampa(cv_efectivo, cal.burstiness_objetivo, cal.burstiness_rango, cal.burstiness_techo, creciente=False)

    valor_mattr = mattr(tokens, cal.mattr_ventana)
    pen_mattr = 0.0
    if len(tokens) >= cal.mattr_ventana:
        pen_mattr = _rampa(valor_mattr, cal.mattr_objetivo, cal.mattr_rango, cal.mattr_techo, creciente=False)

    largos_par = [len(tokenizar(p)) for p in parrafos]
    cv_par = 0.0
    pen_par = 0.0
    if len(largos_par) >= cal.parrafos_minimos and statistics.fmean(largos_par) > 0:
        cv_par = statistics.pstdev(largos_par) / statistics.fmean(largos_par)
        pen_par = _rampa(cv_par, cal.parrafos_cv_objetivo, cal.parrafos_cv_rango, cal.parrafos_cv_techo, creciente=False)

    rep_inicio = 0.0
    pen_inicio = 0.0
    if len(parrafos) >= 3:
        claves = [c for c in (_primera_palabra_plena(p) for p in parrafos) if c]
        conteo = Counter(claves)
        repetidos = sum(c for c in conteo.values() if c > 1)
        rep_inicio = repetidos / len(claves) if claves else 0.0
        pen_inicio = cal.inicio_parrafo_techo * rep_inicio

    total = min(cal.ritmo_techo, pen_burst + pen_mattr + pen_par + pen_inicio)
    detalle = {
        "n_oraciones_medidas": n,
        "media_palabras_oracion": round(media, 2),
        "desv_palabras_oracion": round(desv, 2),
        "burstiness_cv": round(cv, 3),
        "burstiness_cv_efectivo": round(cv_efectivo, 3),
        "mattr": round(valor_mattr, 3),
        "mtld": round(mtld(tokens), 1),
        "ttr": round(len(set(tokens)) / len(tokens), 3) if tokens else 0.0,
        "cv_largo_parrafos": round(cv_par, 3),
        "repeticion_inicio_parrafo": round(rep_inicio, 3),
        "penalizaciones": {
            "burstiness": round(pen_burst, 2),
            "mattr": round(pen_mattr, 2),
            "parrafos_uniformes": round(pen_par, 2),
            "inicio_parrafo": round(pen_inicio, 2),
        },
    }
    return total, detalle


def analizar_texto(
    texto: str,
    *,
    permitir_markdown: bool = False,
    calibracion: Calibracion = CALIBRACION_DEFECTO,
    max_coincidencias: int = 200,
) -> dict[str, Any]:
    """Analiza un texto y devuelve el ``slop_index`` con todas sus métricas.

    ``permitir_markdown`` desactiva la penalización por títulos y viñetas (útil cuando
    el prompt pidió explícitamente una lista); los rótulos en negrita dentro de la
    prosa se siguen penalizando.
    """
    cal = calibracion
    invisibles = detectar_unicode_invisible(texto)
    normal = unicodedata.normalize("NFC", texto)
    minusculas = normal.lower()
    plegado = plegar(normal)

    parrafos = dividir_parrafos(normal)
    oraciones = dividir_oraciones(normal)
    tokens = tokenizar(normal)
    n_palabras = len(tokens)
    por_100 = 100.0 / max(n_palabras, 30)  # piso de 30 palabras para no explotar en textos mínimos

    # --- Léxico ---------------------------------------------------------------
    fin_primer_parrafo = plegado.find(plegar(parrafos[0])) + len(parrafos[0]) if parrafos else 0
    inicio_ultimo_parrafo = plegado.rfind(plegar(parrafos[-1])) if len(parrafos) > 1 else len(plegado) + 1

    coincidencias: list[dict[str, Any]] = []
    peso_total = 0.0
    por_categoria: Counter[str] = Counter()
    por_patron: Counter[str] = Counter()
    for patron, m in _buscar(_COMPILADOS_IA, normal, plegado, minusculas):
        peso = patron.peso
        en_apertura = patron.categoria == "apertura_inflada" and m.start() < fin_primer_parrafo
        en_cierre = patron.categoria == "cierre_sermon" and m.start() >= inicio_ultimo_parrafo
        if en_apertura or en_cierre:
            peso *= cal.bonus_posicion
        peso_total += peso
        por_categoria[patron.categoria] += 1
        por_patron[patron.id] += 1
        if len(coincidencias) < max_coincidencias:
            coincidencias.append(
                {
                    "id": patron.id,
                    "categoria": patron.categoria,
                    "peso": round(peso, 2),
                    "fragmento": _fragmento(normal, m.start(), m.end()),
                    "indice": m.start(),
                }
            )
    coincidencias.sort(key=lambda c: c["indice"])
    densidad = peso_total * por_100
    comp_lexico = _saturar(densidad, cal.lexico_techo, cal.lexico_escala)

    # --- Estructura -----------------------------------------------------------
    n_rayas = len(_RE_RAYA.findall(normal))
    rayas_100 = n_rayas * por_100
    pen_rayas = _rampa(rayas_100, cal.rayas_umbral_100, cal.rayas_rango_100, cal.rayas_techo)

    n_negritas = len(_RE_NEGRITA_ROTULO.findall(normal))
    n_titulos = len(_RE_TITULO_MD.findall(normal))
    n_vinetas = len(_RE_VINETA.findall(normal))
    n_emojis = len(_RE_EMOJI.findall(normal))
    pen_md = n_negritas * cal.negrita_rotulo_peso + n_emojis * cal.emoji_peso
    if not permitir_markdown:
        pen_md += n_titulos * cal.titulo_md_peso + n_vinetas * cal.vineta_peso
    pen_md = min(cal.markdown_techo, pen_md)

    n_oraciones = max(len(oraciones), 1)
    n_triadas_abs = len(_RE_TRIADA_ABSTRACTA.findall(plegado))
    n_triadas = len(_RE_TRIADA_GENERAL.findall(plegado))
    tasa_triadas = n_triadas_abs / n_oraciones
    pen_triadas = _rampa(tasa_triadas, cal.triadas_umbral, cal.triadas_rango, cal.triadas_techo)

    n_conectores = sum(1 for o in oraciones if _CONECTORES_INICIALES.search(plegar(o)))
    ratio_conectores = n_conectores / n_oraciones
    pen_conectores = 0.0
    if len(oraciones) >= 4:
        pen_conectores = _rampa(ratio_conectores, cal.conectores_umbral, cal.conectores_rango, cal.conectores_techo)

    comp_estructura = min(cal.estructura_techo, pen_rayas + pen_md + pen_triadas + pen_conectores)

    # --- Ritmo ----------------------------------------------------------------
    comp_ritmo, detalle_ritmo = _ritmo(oraciones, parrafos, tokens, cal)

    # --- Registro -------------------------------------------------------------
    registro_hits: dict[str, list[str]] = {}
    peso_registro = 0.0
    for patron, m in _buscar(_COMPILADOS_REGISTRO, normal, plegado, minusculas):
        registro_hits.setdefault(patron.categoria, []).append(_fragmento(normal, m.start(), m.end()))
        peso_registro += patron.peso
    comp_registro = _saturar(peso_registro * por_100, cal.registro_techo, cal.registro_escala)
    anclas = len(_ANCLAS_CHILENAS.findall(plegado))

    slop = min(100.0, comp_lexico + comp_estructura + comp_ritmo + comp_registro)
    slop = round(slop, 1)

    return {
        "version": VERSION,
        "slop_index": slop,
        "componentes": {
            "lexico": round(comp_lexico, 2),
            "estructura": round(comp_estructura, 2),
            "ritmo": round(comp_ritmo, 2),
            "registro": round(comp_registro, 2),
        },
        "n_palabras": n_palabras,
        "n_oraciones": len(oraciones),
        "n_parrafos": len(parrafos),
        "densidad_ponderada_100": round(densidad, 3),
        "coincidencias": coincidencias,
        "conteo_por_categoria": dict(por_categoria),
        "conteo_por_patron": dict(por_patron),
        "estructura": {
            "rayas": n_rayas,
            "rayas_por_100": round(rayas_100, 3),
            "negritas_rotulo": n_negritas,
            "titulos_markdown": n_titulos,
            "vinetas": n_vinetas,
            "emojis": n_emojis,
            "triadas": n_triadas,
            "triadas_abstractas": n_triadas_abs,
            "tasa_triadas_abstractas": round(tasa_triadas, 3),
            "conectores_iniciales_ratio": round(ratio_conectores, 3),
            "penalizaciones": {
                "rayas": round(pen_rayas, 2),
                "markdown": round(pen_md, 2),
                "triadas": round(pen_triadas, 2),
                "conectores": round(pen_conectores, 2),
            },
        },
        "ritmo": detalle_ritmo,
        "registro": {
            "senales": registro_hits,
            "anclas_chilenas": anclas,
            "anclas_por_100": round(anclas * por_100, 3),
        },
        "unicode_invisible": invisibles,
        "puertas": {
            "unicode_invisible": invisibles["total"] == 0,
            "slop": slop <= cal.umbral_slop,
        },
    }


def _percentil(valores: Sequence[float], q: float) -> float:
    if not valores:
        return 0.0
    orden = sorted(valores)
    pos = (len(orden) - 1) * q
    bajo, alto = math.floor(pos), math.ceil(pos)
    return orden[bajo] + (orden[alto] - orden[bajo]) * (pos - bajo)


def evaluar_corpus(
    textos: Sequence[str],
    *,
    permitir_markdown: bool = False,
    calibracion: Calibracion = CALIBRACION_DEFECTO,
    incluir_detalle: bool = False,
    top_patrones: int = 25,
) -> dict[str, Any]:
    """Agrega el análisis de una lista de textos y evalúa las puertas a nivel de corpus.

    Puerta slop: la media del ``slop_index`` debe ser ≤ ``umbral_slop``.
    Puerta Unicode: cero caracteres invisibles en todo el corpus (tolerancia cero).
    """
    analisis = [
        analizar_texto(t, permitir_markdown=permitir_markdown, calibracion=calibracion) for t in textos
    ]
    indices = [a["slop_index"] for a in analisis]
    patrones: Counter[str] = Counter()
    categorias: Counter[str] = Counter()
    invisibles_tipo: Counter[str] = Counter()
    for a in analisis:
        patrones.update(a["conteo_por_patron"])
        categorias.update(a["conteo_por_categoria"])
        invisibles_tipo.update(a["unicode_invisible"]["por_tipo"])
    total_palabras = sum(a["n_palabras"] for a in analisis)
    total_invisibles = sum(a["unicode_invisible"]["total"] for a in analisis)

    def _media(clave: str, sub: str | None = None) -> float:
        vals = [a[clave][sub] if sub else a[clave] for a in analisis]
        return round(statistics.fmean(vals), 3) if vals else 0.0

    media_slop = round(statistics.fmean(indices), 2) if indices else 0.0
    resumen: dict[str, Any] = {
        "version": VERSION,
        "n_textos": len(textos),
        "n_palabras": total_palabras,
        "slop_index": {
            "media": media_slop,
            "mediana": round(statistics.median(indices), 2) if indices else 0.0,
            "p10": round(_percentil(indices, 0.10), 2),
            "p90": round(_percentil(indices, 0.90), 2),
            "min": min(indices) if indices else 0.0,
            "max": max(indices) if indices else 0.0,
            "desv": round(statistics.pstdev(indices), 2) if len(indices) > 1 else 0.0,
        },
        "componentes_media": {
            k: round(statistics.fmean(a["componentes"][k] for a in analisis), 2) if analisis else 0.0
            for k in ("lexico", "estructura", "ritmo", "registro")
        },
        "ritmo_media": {
            "burstiness_cv": _media("ritmo", "burstiness_cv"),
            "mattr": _media("ritmo", "mattr"),
            "mtld": _media("ritmo", "mtld"),
        },
        "ia_ismos_por_1000_palabras": round(sum(patrones.values()) * 1000 / max(total_palabras, 1), 2),
        "top_patrones": patrones.most_common(top_patrones),
        "conteo_por_categoria": dict(categorias),
        "unicode_invisible": {
            "total": total_invisibles,
            "textos_afectados": sum(1 for a in analisis if a["unicode_invisible"]["total"] > 0),
            "por_tipo": dict(invisibles_tipo),
        },
        "peores": sorted(range(len(indices)), key=lambda i: indices[i], reverse=True)[:5],
        "puertas": {
            "unicode_invisible": total_invisibles == 0,
            "slop": media_slop <= calibracion.umbral_slop,
        },
        "calibracion": asdict(calibracion),
    }
    if incluir_detalle:
        resumen["detalle"] = analisis
    return resumen


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

_CAMPOS_TEXTO = ("texto", "text", "completion", "output", "respuesta", "generacion", "chosen", "content")


def _extraer_texto(registro: Any, campo: str | None) -> str | None:
    if isinstance(registro, str):
        return registro
    if not isinstance(registro, dict):
        return None
    if campo:
        valor: Any = registro
        for parte in campo.split("."):
            valor = valor.get(parte) if isinstance(valor, dict) else None
        return valor if isinstance(valor, str) else None
    for clave in _CAMPOS_TEXTO:
        if isinstance(registro.get(clave), str):
            return registro[clave]
    mensajes = registro.get("messages")
    if isinstance(mensajes, list):
        for m in reversed(mensajes):
            if isinstance(m, dict) and m.get("role") == "assistant" and isinstance(m.get("content"), str):
                return m["content"]
    return None


def _leer_textos(ruta: Path, campo: str | None) -> list[str]:
    if ruta.suffix.lower() in {".txt", ".md"}:
        return [ruta.read_text(encoding="utf-8")]
    textos: list[str] = []
    with ruta.open(encoding="utf-8") as fh:
        for n, linea in enumerate(fh, start=1):
            if not linea.strip():
                continue
            try:
                registro = json.loads(linea)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{ruta}:{n}: JSON inválido ({exc})") from exc
            texto = _extraer_texto(registro, campo)
            if texto is None:
                raise SystemExit(f"{ruta}:{n}: no encontré un campo de texto (usa --campo)")
            textos.append(texto)
    return textos


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m cadencia_cl.slopbench",
        description="SlopBench-CL: IA-ismos, cadencia y Unicode invisible en prosa en español chileno.",
    )
    parser.add_argument("archivo", type=Path, help="JSONL (un texto por línea), .txt o .md")
    parser.add_argument("--campo", help="campo con el texto (admite rutas con punto, p. ej. 'salida.texto')")
    parser.add_argument("--markdown", action="store_true", help="no penalizar títulos ni viñetas")
    parser.add_argument("--detalle", action="store_true", help="incluir el análisis de cada texto")
    parser.add_argument("--umbral", type=float, default=CALIBRACION_DEFECTO.umbral_slop,
                        help="umbral de la puerta slop (media del corpus)")
    parser.add_argument("--estricto", action="store_true",
                        help="código de salida 1 si alguna puerta falla")
    args = parser.parse_args(argv)

    textos = _leer_textos(args.archivo, args.campo)
    cal = Calibracion(umbral_slop=args.umbral)
    resumen = evaluar_corpus(textos, permitir_markdown=args.markdown, calibracion=cal, incluir_detalle=args.detalle)
    json.dump(resumen, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    if args.estricto and not all(resumen["puertas"].values()):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
