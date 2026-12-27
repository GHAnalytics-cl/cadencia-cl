#!/usr/bin/env python3
"""Revisor determinista de la Skill escritura-chilena-humana.

Le pone nota (0-100) a un texto en español de Chile y lista, con línea y fragmento,
qué corregir para que lea como prosa humana. No usa LLM, red ni dependencias: solo la
biblioteca estándar de Python 3.8+. Mismo texto, mismos argumentos, mismo resultado.

Uso rápido (la IA que trae la Skill debería correrlo antes de entregar)::

    python3 revisar.py borrador.md
    python3 revisar.py borrador.md --genero columna --palabras 600
    python3 revisar.py borrador.md --min 450 --max 700 --pauta pauta.txt
    cat borrador.md | python3 revisar.py - --json

Qué mide:

* **Bloqueantes** (reprueban aunque el resto esté perfecto): Unicode invisible, markdown
  no pedido, voz de asistente, firmas o "Lee también", palabras en inglés u otros
  alfabetos, largo fuera de rango, texto cortado, bucles y oraciones repetidas, JSON
  inválido cuando se pidió JSON.
* **Clichés de IA** (catálogo de ~110 patrones del español): "no es solo X, es Y",
  "en un mundo cada vez más", "cabe destacar", cierres de sermón, etc.
* **Firma estadística**: un modelo logístico calibrado contra prosa periodística chilena
  pre-2022 vs textos de LLM escritos sobre la misma pauta (ritmo de oraciones, párrafos,
  puntuación, diversidad léxica, vocabulario con sabor a IA). Dice qué rasgos te alejan
  de un humano y hacia dónde moverlos.
* **Fidelidad** (si pasas ``--pauta``): cifras y citas textuales que no están en la pauta.

Salida: nota, veredicto (APROBADO si nota >= umbral y cero bloqueantes) y la lista de
problemas ordenada por lo que más resta. Código de salida 0 si aprueba, 1 si no.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import unicodedata
from collections import Counter

VERSION = "revisar-cl/7.1.0"

# Bandas p10–p90 empíricas por subgénero (26.980 artículos chilenos pre-2022-11 en 25 medios + SciELO Chile para paper)
PERFILES_GENERO = {
    "noticia": {
        "cv_oracion": (0.381, 0.678), "media_oracion": (19.4, 41.8), "oraciones_parrafo": (1.08, 2.50),
        "comas_oracion": (1.00, 3.17), "dos_puntos_100": (0.0, 0.47), "comillas_100": (0.0, 1.61),
        "cifras_100": (0.20, 3.86), "propios_100": (4.16, 15.48), "nominal_100": (2.52, 6.99),
        "inicio_articulo": (0.07, 0.43), "diversidad_inicios": (0.63, 1.00),
    },
    "columna": {
        "cv_oracion": (0.407, 0.706), "media_oracion": (19.0, 40.2), "oraciones_parrafo": (1.60, 4.75),
        "comas_oracion": (1.00, 2.92), "dos_puntos_100": (0.0, 0.48), "comillas_100": (0.0, 1.17),
        "cifras_100": (0.0, 2.32), "propios_100": (1.12, 8.03), "nominal_100": (2.69, 7.14),
        "inicio_articulo": (0.06, 0.35), "diversidad_inicios": (0.62, 0.92),
    },
    "editorial": {
        "cv_oracion": (0.384, 0.688), "media_oracion": (19.6, 42.6), "oraciones_parrafo": (1.25, 3.42),
        "comas_oracion": (0.91, 3.40), "dos_puntos_100": (0.0, 0.44), "comillas_100": (0.0, 0.98),
        "cifras_100": (0.0, 6.01), "propios_100": (1.00, 9.66), "nominal_100": (2.61, 7.42),
        "inicio_articulo": (0.00, 0.38), "diversidad_inicios": (0.62, 1.00),
    },
    "reportaje": {
        "cv_oracion": (0.443, 0.808), "media_oracion": (14.5, 35.0), "oraciones_parrafo": (1.37, 4.57),
        "comas_oracion": (0.87, 2.65), "dos_puntos_100": (0.0, 0.92), "comillas_100": (0.0, 1.44),
        "cifras_100": (0.17, 9.43), "propios_100": (2.27, 14.69), "nominal_100": (2.21, 6.61),
        "inicio_articulo": (0.05, 0.35), "diversidad_inicios": (0.56, 0.90),
    },
    "paper": {
        "cv_oracion": (0.415, 0.740), "media_oracion": (22.6, 42.0), "oraciones_parrafo": (2.33, 7.50),
        "comas_oracion": (1.26, 3.54), "dos_puntos_100": (0.00, 0.78), "comillas_100": (0.00, 0.95),
        "cifras_100": (0.77, 8.20), "propios_100": (1.70, 9.49), "nominal_100": (3.63, 8.73),
        "inicio_articulo": (0.07, 0.40), "diversidad_inicios": (0.59, 0.90),
    },
}

# >>> CALIBRACION (generado por scripts/calibrar_revisor.py; no editar a mano)
CALIBRACION = {
 "version": "cl-2026-12-v5",
 "intercepto": 4.6875,
 "rasgos": {
  "cv_oracion": {
   "media": 0.5358,
   "desv": 0.1322,
   "peso": 1.3264,
   "p10": 0.393,
   "p90": 0.691
  },
  "frac_cortas": {
   "media": 0.0817,
   "desv": 0.1049,
   "peso": -0.3343,
   "p10": 0.0,
   "p90": 0.205
  },
  "frac_largas": {
   "media": 0.3282,
   "desv": 0.2143,
   "peso": -0.3382,
   "p10": 0.074,
   "p90": 0.636
  },
  "media_oracion": {
   "media": 29.8165,
   "desv": 10.1484,
   "peso": 1.8131,
   "p10": 18.928,
   "p90": 42.527
  },
  "oraciones_parrafo": {
   "media": 2.3241,
   "desv": 1.2798,
   "peso": -0.2744,
   "p10": 1.149,
   "p90": 4.0
  },
  "comas_oracion": {
   "media": 1.978,
   "desv": 0.9794,
   "peso": -0.1912,
   "p10": 0.96,
   "p90": 3.186
  },
  "dos_puntos_100": {
   "media": 0.1756,
   "desv": 0.3312,
   "peso": -1.274,
   "p10": 0.0,
   "p90": 0.505
  },
  "punto_coma_100": {
   "media": 0.1514,
   "desv": 0.3492,
   "peso": -0.0434,
   "p10": 0.0,
   "p90": 0.454
  },
  "rayas_100": {
   "media": 0.074,
   "desv": 0.2695,
   "peso": -0.5573,
   "p10": 0.0,
   "p90": 0.268
  },
  "parentesis_100": {
   "media": 0.4136,
   "desv": 0.7822,
   "peso": 0.1307,
   "p10": 0.0,
   "p90": 0.979
  },
  "comillas_100": {
   "media": 0.6099,
   "desv": 0.6449,
   "peso": 0.1381,
   "p10": 0.0,
   "p90": 1.473
  },
  "preguntas_100": {
   "media": 0.1174,
   "desv": 0.2614,
   "peso": 0.755,
   "p10": 0.0,
   "p90": 0.423
  },
  "mattr": {
   "media": 0.7985,
   "desv": 0.0261,
   "peso": -0.3227,
   "p10": 0.767,
   "p90": 0.828
  },
  "mente_100": {
   "media": 0.5334,
   "desv": 0.4087,
   "peso": 0.1222,
   "p10": 0.0,
   "p90": 1.105
  },
  "nominal_100": {
   "media": 4.6548,
   "desv": 1.7745,
   "peso": -0.5793,
   "p10": 2.559,
   "p90": 6.89
  },
  "gerundio_100": {
   "media": 0.5101,
   "desv": 0.4457,
   "peso": -0.3899,
   "p10": 0.0,
   "p90": 1.155
  },
  "conectores_inicio": {
   "media": 0.0554,
   "desv": 0.076,
   "peso": 0.1446,
   "p10": 0.0,
   "p90": 0.16
  },
  "triadas_100": {
   "media": 0.1963,
   "desv": 0.2522,
   "peso": 0.8224,
   "p10": 0.0,
   "p90": 0.521
  },
  "cifras_100": {
   "media": 1.5309,
   "desv": 1.9403,
   "peso": 0.6324,
   "p10": 0.0,
   "p90": 3.419
  },
  "propios_100": {
   "media": 7.3322,
   "desv": 5.2374,
   "peso": 0.2821,
   "p10": 1.787,
   "p90": 14.017
  },
  "diversidad_inicios": {
   "media": 0.7878,
   "desv": 0.129,
   "peso": 0.1,
   "p10": 0.616,
   "p90": 1.0
  },
  "lexico_ia": {
   "media": -0.2769,
   "desv": 1.1886,
   "peso": -1.7077,
   "p10": -1.691,
   "p90": 1.113
  },
  "inicio_articulo": {
   "media": 0.2213,
   "desv": 0.137,
   "peso": -0.9871,
   "p10": 0.071,
   "p90": 0.4
  },
  "inicio_complemento": {
   "media": 0.2336,
   "desv": 0.134,
   "peso": -0.4143,
   "p10": 0.075,
   "p90": 0.407
  }
 },
 "lexico": {
  "capacidad": 2.048,
  "dijo": -2.035,
  "busca": 1.906,
  "aumento": -1.786,
  "gestion": 1.781,
  "escenario": 1.667,
  "institucional": 1.643,
  "resultado": 1.639,
  "modelo": 1.592,
  "anterior": -1.531,
  "creo": -1.417,
  "logica": 1.413,
  "acuerdo": -1.366,
  "problema": 1.359,
  "van": -1.325,
  "propio": 1.306,
  "respuesta": 1.303,
  "publica": 1.289,
  "respecto": -1.284,
  "mayores": -1.281,
  "cuenta": -1.276,
  "deja": 1.272,
  "especial": -1.27,
  "mayor": -1.268,
  "pregunta": 1.257,
  "riesgo": 1.248,
  "sentido": -1.245,
  "aquellos": -1.225,
  "cifra": 1.213,
  "queda": 1.213,
  "tecnica": 1.202,
  "razones": -1.2,
  "estabilidad": 1.197,
  "informacion": -1.195,
  "crecimiento": 1.187,
  "parece": 1.171,
  "poblacion": -1.167,
  "entender": 1.159,
  "administrado": -1.157,
  "fenomeno": 1.155,
  "ejercicio": 1.145,
  "nivel": -1.145,
  "estructura": 1.142,
  "domingo": -1.141,
  "conocer": -1.141,
  "estatal": 1.139,
  "sea": 1.135,
  "seria": -1.135,
  "estrategia": 1.124,
  "resistencia": 1.122,
  "ministros": -1.119,
  "opinion": 1.119,
  "presion": 1.119,
  "instituciones": 1.111,
  "propia": 1.11,
  "partir": -1.106,
  "hijos": -1.098,
  "explico": -1.098,
  "nosotros": -1.098,
  "partidos": -1.093,
  "tension": 1.092,
  "presencia": 1.091,
  "control": 1.089,
  "costo": 1.083,
  "silencio": 1.082,
  "estructural": 1.076,
  "noticias": -1.072,
  "realidad": 1.062,
  "autoridad": 1.062,
  "orden": 1.062,
  "sabado": -1.058,
  "pese": -1.056,
  "apenas": 1.054,
  "comunidad": 1.053,
  "concepcion": -1.041,
  "posicion": 1.041,
  "continuar": -1.04,
  "entrevista": -1.039,
  "solidario": -1.039,
  "horas": -1.037,
  "dicho": -1.022,
  "real": 1.015,
  "sigue": 1.01,
  "radio": -1.01,
  "razonable": -1.01,
  "juego": 1.007,
  "presupuesto": 1.004,
  "privados": -1.003,
  "debiera": -1.003,
  "junto": -1.0
 },
 "patrones": {
  "no_es_solo_sino": 1.5,
  "no_es_solo_es": 1.5,
  "no_se_trata_de": 1.39,
  "no_es_x_es_y": 1.5,
  "no_es_x_coma_es_y": 1.24,
  "no_es_x_sino_y": 1.5,
  "no_viene_sino": 1.0,
  "no_es_mas_solo_es": 1.0,
  "anuncia_ironia": 0.61,
  "a_mi_juicio": 1.0,
  "falsa_disyuntiva": 1.0,
  "enumeracion_ordinal": 0.32,
  "no_lujo_necesidad": 1.0,
  "mas_que_un_es_un": 1.0,
  "no_solo_sino_tambien": 0.35,
  "lejos_de_ser": 0.76,
  "la_pregunta_no_es": 1.0,
  "no_es_casualidad": 1.0,
  "en_un_mundo": 0.73,
  "en_la_era": 1.0,
  "en_la_actualidad": 0.25,
  "hoy_en_dia": 0.25,
  "panorama_dinamico": 1.0,
  "hemos_sido_testigos": 0.25,
  "tiempos_inmemoriales": 1.0,
  "imagina_un_mundo": 1.0,
  "vivimos_en": 1.0,
  "ultimos_anos_transformado": 1.0,
  "uno_de_los_mas": 1.0,
  "apertura_existencial": 1.0,
  "cabe_destacar": 0.25,
  "es_importante_senalar": 0.25,
  "resulta_fundamental": 0.25,
  "vale_la_pena_destacar": 1.0,
  "sin_lugar_a_dudas": 0.25,
  "es_innegable": 1.0,
  "en_conclusion": 0.25,
  "papel_crucial": 0.25,
  "juega_un_papel": 0.25,
  "en_este_contexto": 0.25,
  "dicho_esto": 1.0,
  "en_ultima_instancia": 0.81,
  "de_manera_integral": 0.29,
  "enfoque_integral": 1.0,
  "de_cara_al_futuro": 1.0,
  "amplia_gama": 0.25,
  "la_clave_esta_en": 1.0,
  "pone_de_manifiesto": 0.54,
  "aprovechar_al_maximo": 1.0,
  "todo_su_potencial": 1.0,
  "tapiz": 1.0,
  "tejer": 1.18,
  "navegar_complejidades": 1.0,
  "complejidades": 0.25,
  "paisaje_abstracto": 1.0,
  "ecosistema_abstracto": 1.0,
  "faro": 1.0,
  "piedra_angular": 0.32,
  "catalizador": 1.0,
  "testimonio_de": 1.0,
  "viaje_metafora": 0.77,
  "sumergirse": 1.0,
  "desbloquear": 1.0,
  "constante_evolucion": 1.0,
  "transformador": 1.0,
  "vibrante": 0.8,
  "fascinante": 0.52,
  "meticuloso": 1.0,
  "intrincado": 1.0,
  "matizado": 1.0,
  "resiliencia": 0.56,
  "holistico": 1.0,
  "multifacetico": 1.0,
  "sinergia": 0.58,
  "empoderar": 0.25,
  "robusto": 1.15,
  "delicado_equilibrio": 1.0,
  "huella_imborrable": 1.0,
  "elevar_experiencia": 1.0,
  "mosaico_crisol": 1.0,
  "mundo_de_posibilidades": 1.0,
  "en_el_corazon_de": 0.67,
  "pasos_agigantados": 1.0,
  "abrir_puertas": 0.77,
  "futuro_prometedor": 1.0,
  "sin_precedentes": 0.73,
  "en_aras_de": 1.0,
  "herramienta_poderosa": 1.0,
  "crucial": 0.25,
  "abordar": 0.25,
  "desafios_oportunidades": 1.0,
  "fomentar_promover": 1.0,
  "en_este_articulo": 1.0,
  "a_continuacion": 1.0,
  "exploremos": 1.0,
  "pregunta_retorica": 1.0,
  "y_es_que": 0.25,
  "solo_asi_podremos": 1.0,
  "futuro_depende": 1.0,
  "en_nuestras_manos": 1.0,
  "juntos_podemos": 1.0,
  "es_hora_de": 1.0,
  "camino_largo_pero": 1.0,
  "nunca_tan_importante": 1.0,
  "al_final_del_dia": 0.94,
  "recordemos_que": 0.25,
  "todos_tenemos_rol": 1.0,
  "tarea_de_todos": 1.0,
  "gerundio_cola": 0.83,
  "lo_que_reformula": 0.79,
  "dos_puntos_dramaticos": 0.73,
  "desde_hasta": 1.0,
  "cadena_abstractos": 0.32,
  "perifrasis_nominal": 1.0,
  "sujeto_fantasma": 1.16,
  "hedging": 0.25,
  "balance_artificial": 0.61,
  "concesion_diplomatica": 1.0,
  "doblete": 1.0,
  "impersonal_burocratico": 0.25,
  "consolida_como": 1.01,
  "anuncio_estructura": 1.5,
  "cierre_tibio": 1.0,
  "pregunta_puente": 0.93,
  "frase_lapidaria_final": 1.0,
  "cierre_seguira_siendo": 1.0,
  "linkedin_slop": 1.0,
  "este_diario_anunciado": 1.0,
  "objecion_molde": 1.0,
  "cierre_mientras_seguira": 1.0,
  "eco_consigna": 1.0,
  "debe_dejar_de_ser": 1.0,
  "en_la_misma_linea": 1.0,
  "paper_slop": 1.0,
  "x_slop": 1.0
 },
 "umbral_aprobado": 75
}
# <<< CALIBRACION

# ---------------------------------------------------------------------------
# Normalización y segmentación
# ---------------------------------------------------------------------------


def plegar(texto):
    """Minúsculas sin tildes (conserva la ñ). Mantiene el largo 1:1."""
    salida = []
    for c in texto:
        b = c.lower()
        if len(b) != 1:
            b = c
        if b == "ñ":
            salida.append(b)
            continue
        base = "".join(ch for ch in unicodedata.normalize("NFD", b) if not unicodedata.combining(ch))
        salida.append(base if len(base) == 1 else b)
    return "".join(salida)


_ABREVIATURAS = frozenset(
    "sr sra srta sres dr dra lic ing prof arq abg art arts inc etc ej av avda n nº num pag "
    "pags vol cap cia ltda uu min max aprox gral cnel tte sto sta depto dpto of tel km mr "
    "mrs vs fig op cit ibid p pp s ss u".split()
)
_RE_FIN_ORACION = re.compile(r"[.!?…]+[\"»”’)\]]*\s+(?=[¿¡\"«“(\[—–-]?\s*[A-ZÁÉÍÓÚÑÜ0-9])")
_RE_PALABRA = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*|\d{1,2}:\d{2}|\d+(?:[.,]\d+)*", re.UNICODE)


def dividir_parrafos(texto):
    texto = texto.strip()
    if not texto:
        return []
    partes = re.split(r"\n\s*\n", texto) if re.search(r"\n\s*\n", texto) else texto.split("\n")
    return [p.strip() for p in partes if p.strip()]


def dividir_oraciones(texto):
    oraciones = []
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
            frag = linea[inicio : m.end()].strip()
            if frag:
                oraciones.append(frag)
            inicio = m.end()
        resto = linea[inicio:].strip()
        if resto:
            oraciones.append(resto)
    return oraciones


def tokenizar(texto):
    return [t.lower() for t in _RE_PALABRA.findall(texto)]


def contar_palabras(texto):
    return len(_RE_PALABRA.findall(texto))


def mattr(tokens, ventana=50):
    n = len(tokens)
    if n == 0:
        return 0.0
    if n <= ventana:
        return len(set(tokens)) / n
    conteo = Counter(tokens[:ventana])
    suma = len(conteo) / ventana
    for i in range(ventana, n):
        s = tokens[i - ventana]
        conteo[s] -= 1
        if conteo[s] == 0:
            del conteo[s]
        conteo[tokens[i]] += 1
        suma += len(conteo) / ventana
    return suma / (n - ventana + 1)


def _linea_de(texto, indice):
    return texto.count("\n", 0, indice) + 1


def _fragmento(texto, ini, fin, margen=25):
    a = max(0, ini - margen)
    b = min(len(texto), fin + margen)
    frag = texto[a:b].replace("\n", " ").strip()
    return ("…" if a > 0 else "") + frag + ("…" if b < len(texto) else "")


# ---------------------------------------------------------------------------
# Catálogo de clichés (regex sobre texto plegado: minúsculas, sin tildes, con ñ)
# ---------------------------------------------------------------------------

_SOLO = r"(?:solo|solamente|simplemente|unicamente|tan solo|meramente|nada mas)"
_SER = r"(?:es|son|fue|fueron|era|eran|sera|seran)"
_NF = r"[^.;!?\n]"

# (id, categoría, peso, regex, consejo)
CATALOGO = [
    # Contraste negado
    ("no_es_solo_sino", "contraste_negado", 3.0, rf"\bno (?:se trata|{_SER}) {_SOLO}\b{_NF}{{1,90}}?\bsino\b",
     "Borra la mitad negada y afirma directo lo que sí es."),
    ("no_es_solo_es", "contraste_negado", 3.0, rf"\bno {_SER} {_SOLO}\b{_NF}{{1,90}}?[,;:—–]\s*{_SER}\b",
     "Borra «no es solo X»: di lo que es con un dato."),
    ("no_se_trata_de", "contraste_negado", 3.0,
     rf"\bno (?:se trata|es cuestion) de {_NF}{{1,90}}?[.;,:—–]\s*(?:se trata|es cuestion) de\b",
     "Quita el «no se trata de… se trata de». Di la idea."),
    ("no_es_x_es_y", "contraste_negado", 2.0, rf"\bno {_SER} {_NF}{{1,50}}?\.\s+{_SER} {_NF}{{1,60}}?\.",
     "«No es X. Es Y.»: tic reconocible. Afirma Y y muéstralo."),
    ("no_es_x_coma_es_y", "contraste_negado", 2.0,
     rf"\bno {_SER} (?:un|una|el|la|lo) [^\W\d_]+(?: [^\W\d_]+)?,\s*{_SER} (?:un|una|el|la|lo|alguien|algo) [^\W\d_]+",
     "«No es una llave, es un candado»: antítesis de manual. Di qué pasa, sin la figura."),
    ("no_es_x_sino_y", "contraste_negado", 1.5,
     rf"\bno {_SER} (?:un|una|el|la) [^\W\d_]+(?: [^\W\d_]+){{0,3}},?\s*sino (?:un|una|el|la|que|de|en) [^\W\d_]+",
     "«No es X, sino Y»: antítesis de manual. Afirma directo lo que sí es."),
    ("no_viene_sino", "contraste_negado", 2.0,
     rf"\bno (?:viene|nace|surge|proviene|depende|parte|sale) de {_NF}{{1,70}}?,\s*sino de\b",
     "«No viene de X, sino de Y»: fórmula de contraste negado. Di directo de dónde viene."),
    ("no_es_mas_solo_es", "contraste_negado", 2.0,
     rf"\bno (?:es|son|resulta|parece) mas [a-zñ]{{3,}}{_NF}{{0,40}}?[;,]\s*(?:solo|simplemente|apenas) (?:es|son) mas [a-zñ]{{3,}}\b",
     "«No es más X; solo es más Y»: antítesis de manual. Di el efecto concreto."),
    ("anuncia_ironia", "muletilla", 1.5, r"\blo (?:ironico|paradojico) (?:es|resulta) que\b|\bparadojicamente\b|\bironicamente\b",
     "Anunciar la ironía la mata. Muestra la contradicción sin rotularla."),
    ("a_mi_juicio", "muletilla", 1.5, r"\b(?:a mi juicio|en mi opinion|desde mi punto de vista|personalmente,? (?:creo|pienso))\b",
     "Muletilla de opinión (la prensa chilena casi no la usa): si la columna es tuya, afirma y listo."),
    ("falsa_disyuntiva", "contraste_negado", 2.0, r"\bfalsa (?:disyuntiva|dicotomia|oposicion)\b|\bel debate no es\b",
     "«Falsa disyuntiva»: fórmula de LLM. Di qué opción defiendes y por qué."),
    ("enumeracion_ordinal", "estructura", 2.0,
     r"(?:^|[.!?]\s+)(?:primero|en primer lugar),{_NF}*?[.;]\s*(?:\w+\s+){0,3}?(?:segundo|en segundo lugar),".replace("{_NF}", _NF),
     "«Primero…, segundo…»: estructura de informe. En una columna, desarrolla una propuesta en prosa."),
    ("no_lujo_necesidad", "contraste_negado", 3.0,
     rf"\bno {_SER} (?:un|una) (?:lujo|opcion|moda|capricho|accesorio){_NF}{{0,40}}?{_SER} (?:una|un) (?:necesidad|obligacion|urgencia|imperativo)",
     "Frase hecha. Muestra la necesidad con un caso."),
    ("mas_que_un_es_un", "contraste_negado", 2.0, rf"\bmas que (?:un|una|el|la) {_NF}{{1,60}}?,\s*{_SER} (?:un|una|el|la)\b",
     "«Más que un X, es un Y»: afirma Y sin el contraste."),
    ("no_solo_sino_tambien", "contraste_negado", 0.75, rf"\bno solo\b{_NF}{{1,120}}?\bsino (?:tambien|ademas)\b",
     "Si se repite, une con «y» y ahorra el «no solo… sino también»."),
    ("lejos_de_ser", "contraste_negado", 1.5, r"\blejos de ser\b", "Di lo que es, no lo que está lejos de ser."),
    ("la_pregunta_no_es", "contraste_negado", 2.0,
     r"\bla (?:verdadera )?(?:pregunta|cuestion|clave) no es (?:si|que|como|cuanto)\b",
     "Haz la pregunta buena directamente."),
    ("no_es_casualidad", "contraste_negado", 1.5, r"\bno es (?:casualidad|coincidencia|un secreto|ningun secreto) que\b",
     "Borra «no es casualidad que» y di la causa."),
    # Aperturas infladas
    ("en_un_mundo", "apertura_inflada", 3.0,
     r"\ben un mundo (?:cada vez mas|en constante|donde|en el que|globalizado|interconectado|cambiante|hiperconectado|que cambia)",
     "Parte por el hecho o la escena concreta."),
    ("en_la_era", "apertura_inflada", 2.5,
     r"\ben (?:la|esta) (?:era|epoca) (?:digital|actual|moderna|de la informacion|de la inteligencia artificial|tecnologica)\b",
     "Borra la época; parte por el hecho."),
    ("en_la_actualidad", "apertura_inflada", 1.0, r"\ben la actualidad\b", "Usa «hoy» o da la fecha."),
    ("hoy_en_dia", "apertura_inflada", 1.0, r"\bhoy (?:en )?dia\b", "Usa «hoy» o la fecha concreta."),
    ("panorama_dinamico", "apertura_inflada", 3.0,
     r"\ben (?:el|un|este) (?:dinamico|vertiginoso|complejo|cambiante|competitivo|actual) (?:mundo|panorama|escenario|entorno|contexto|paisaje)\b",
     "Frase de folleto. Di qué pasó."),
    ("hemos_sido_testigos", "apertura_inflada", 2.0, r"\b(?:hemos sido testigos|hemos presenciado|somos testigos)\b",
     "Cuenta lo que pasó sin el «hemos sido testigos»."),
    ("tiempos_inmemoriales", "apertura_inflada", 2.5,
     r"\b(?:desde tiempos inmemoriales|desde los albores|a lo largo de la historia de la humanidad)\b",
     "Borra la historia universal; parte por el caso."),
    ("imagina_un_mundo", "apertura_inflada", 2.5,
     r"\bimagin(?:a|e|emos|ate)(?: por un momento)? (?:un|una) (?:mundo|ciudad|pais|futuro|sociedad)\b",
     "No pidas imaginar: muestra un caso real."),
    ("vivimos_en", "apertura_inflada", 2.0, r"\bvivimos (?:en )?(?:un mundo|una epoca|tiempos|una era)\b",
     "Borra el diagnóstico de época."),
    ("ultimos_anos_transformado", "apertura_inflada", 1.5,
     r"\ben (?:los ultimos|las ultimas) (?:años|decadas),? (?:el|la|los|las) [a-zñ ]{1,40}?(?:ha|han) (?:experimentado|transformado|evolucionado)",
     "Da el año y el cambio concreto."),
    ("uno_de_los_mas", "apertura_inflada", 1.0,
     r"(?:^|\n)[^\n.]{0,60}\b(?:es|se ha convertido en|constituye) (?:uno|una) de (?:los|las) (?:mayores|principales|mas (?:importantes|grandes|relevantes|urgentes|complejos|complejas))\b",
     "Apertura genérica. Parte por un hecho que lo demuestre."),
    ("apertura_existencial", "apertura_inflada", 1.5,
     r"\A\s*(?:hay|existe|existen)\s+(?:un|una)\s+(?:paradoja|fenomeno|tension|costumbre|idea|mito|realidad|problema|dilema|brecha|constante|sensacion|verdad)\b",
     "Apertura existencial («Hay una paradoja…», 36× más común en IA que en columnas chilenas). Entra por el hecho o la escena."),
    # Muletillas
    ("cabe_destacar", "muletilla", 1.5, r"\bcabe (?:destacar|señalar|mencionar|resaltar|recalcar|subrayar|precisar)\b",
     "Bórrala y di la idea."),
    ("es_importante_senalar", "muletilla", 2.5,
     r"\bes (?:importante|fundamental|crucial|esencial|clave|necesario|vital|relevante|imprescindible) (?:destacar|señalar|mencionar|tener en cuenta|recordar|considerar|subrayar|reconocer|entender|comprender|resaltar|notar|enfatizar)\b",
     "Borra el anuncio («es importante señalar») y di la idea."),
    ("resulta_fundamental", "muletilla", 2.0,
     r"\bresulta (?:fundamental|crucial|esencial|clave|imprescindible|vital|indispensable)\b",
     "Di qué pasa si no se hace; eso muestra la importancia."),
    ("vale_la_pena_destacar", "muletilla", 2.0, r"\bvale la pena (?:destacar|mencionar|señalar|resaltar|recordar)\b",
     "Bórrala y di la idea."),
    ("sin_lugar_a_dudas", "muletilla", 1.5,
     r"\b(?:sin lugar a (?:dudas|duda)|sin duda alguna|no cabe (?:la menor )?duda(?: de)? que)\b",
     "Borra el énfasis; si es cierto, el dato lo prueba."),
    ("es_innegable", "muletilla", 1.5, r"\bes (?:innegable|indudable|indiscutible) que\b", "Borra y afirma."),
    ("en_conclusion", "muletilla", 2.0,
     r"(?:^|[.\n]\s*)(?:en conclusion|en resumen|en sintesis|para concluir|para finalizar|a modo de cierre|en suma)\b",
     "No anuncies el cierre ni resumas: termina con un dato o una exigencia."),
    ("papel_crucial", "muletilla", 2.0,
     r"\b(?:un|el|su) (?:papel|rol) (?:crucial|fundamental|clave|vital|esencial|preponderante|protagonico|determinante|central|primordial)\b",
     "Di qué hace exactamente (financia, decide, atiende…)."),
    ("juega_un_papel", "muletilla", 2.0, r"\b(?:juega|juegan|jugara|desempeña|desempeñan) un (?:papel|rol)\b",
     "Di qué hace exactamente."),
    ("en_este_contexto", "muletilla", 0.75, r"\ben (?:este|ese|dicho) (?:contexto|sentido|marco|escenario)\b",
     "Conector vacío: bórralo."),
    ("dicho_esto", "muletilla", 1.5, r"\b(?:dicho esto|dicho lo anterior|con esto en mente)\b", "Bórralo."),
    ("en_ultima_instancia", "muletilla", 1.0, r"\ben ultima instancia\b", "Bórralo."),
    ("de_manera_integral", "muletilla", 1.5,
     r"\bde (?:manera|forma|modo) (?:significativa|integral|holistica|efectiva|eficaz|sostenible|exponencial|transversal|estrategica)\b",
     "Cuantifica o borra el adverbio."),
    ("enfoque_integral", "muletilla", 2.0,
     r"\b(?:enfoque|mirada|vision|abordaje) (?:integral|holistico|holistica|multidimensional|multifacetico|sistemico|360)\b",
     "Di qué incluye el enfoque, con nombres."),
    ("de_cara_al_futuro", "muletilla", 1.5, r"\b(?:de cara al futuro|mirando (?:hacia )?(?:el|al) futuro)\b",
     "Di el plazo concreto."),
    ("amplia_gama", "muletilla", 1.5,
     r"\b(?:una amplia (?:gama|variedad|serie) de|un amplio (?:abanico|espectro) de|un sinfin de|una miriada de|un sinnumero de)\b",
     "Nombra dos ejemplos en vez de «una amplia gama»."),
    ("la_clave_esta_en", "muletilla", 2.0, r"\bla clave (?:esta|reside|radica|se encuentra) en\b", "Di la idea sin «la clave está en»."),
    ("pone_de_manifiesto", "muletilla", 1.0, r"\b(?:pone|ponen|puso|pusieron) de (?:manifiesto|relieve)\b",
     "Usa «muestra»."),
    ("aprovechar_al_maximo", "muletilla", 2.0, r"\b(?:aprovechar|aprovechando|aprovecha) (?:al maximo|el poder|todo el potencial)\b",
     "Frase de folleto."),
    ("todo_su_potencial", "muletilla", 1.5, r"\b(?:todo )?su (?:verdadero |pleno |maximo )?potencial\b", "Di qué podría lograr, en concreto."),
    # Léxico de LLM
    ("tapiz", "lexico_ia", 3.0, r"\btapi(?:z|ces)\b", "Metáfora de LLM. Bórrala."),
    ("tejer", "lexico_ia", 2.0, r"\b(?:entretej\w*|tejido social|tej(?:e|en|io|ieron|iendo) (?:redes|lazos|historias|una))\b",
     "Metáfora gastada: di la relación concreta."),
    ("navegar_complejidades", "lexico_ia", 3.0,
     r"\bnaveg(?:ar|ando|amos|a|an)(?: por| en)? (?:las|los|este|esta|un|una|estas|estos)? ?(?:complejidades|desafios|aguas|incertidumbres?|panorama|retos|laberinto|mares)\b",
     "Metáfora de LLM. Di qué hay que hacer."),
    ("complejidades", "lexico_ia", 1.0, r"\bcomplejidades\b", "Nombra el problema concreto."),
    ("paisaje_abstracto", "lexico_ia", 2.5,
     r"\bpaisaje (?:digital|politico|economico|mediatico|actual|tecnologico|empresarial|educativo|laboral|social|cultural|regulatorio|financiero)\b",
     "«Paisaje X» es calco del inglés. Di «la política», «el mercado»."),
    ("ecosistema_abstracto", "lexico_ia", 2.0,
     r"\becosistema (?:digital|emprendedor|de innovacion|empresarial|tecnologico|educativo|financiero|de startups|productivo|mediatico|de salud)\b",
     "Nombra a los actores en vez de «ecosistema»."),
    ("faro", "lexico_ia", 3.0, r"\bfaro de (?:esperanza|luz|progreso)\b|\b(?:un|como) faro (?:de|que|para)\b", "Metáfora de LLM."),
    ("piedra_angular", "lexico_ia", 2.5, r"\bpiedras? angulare?s?\b", "Di qué sostiene exactamente."),
    ("catalizador", "lexico_ia", 1.5, r"\bcatalizador(?:a|es|as)?\b", "Di qué provocó."),
    ("testimonio_de", "lexico_ia", 2.5,
     r"\b(?:es|son|constituye|constituyen|se erige como|sirve como|queda como) (?:un |el )?(?:fiel |claro |vivo |poderoso |verdadero )?testimonio (?:de|del)\b",
     "Calco de «testament to». Bórralo."),
    ("viaje_metafora", "lexico_ia", 2.0,
     r"\b(?:un|este|el|nuestro) (?:(?:viaje|camino) (?:hacia|de transformacion|de descubrimiento|de autodescubrimiento|de crecimiento|apasionante|fascinante)|recorrido (?:de transformacion|de descubrimiento|de autodescubrimiento|de crecimiento|apasionante|fascinante))\b",
     "Metáfora de viaje: di el proceso concreto."),
    ("sumergirse", "lexico_ia", 2.0,
     r"\b(?:sumerg(?:irse|irnos|ete|amonos|imonos)|adentr(?:arnos|emonos|arse|ate) en|profundicemos)\b",
     "Voz de guía turístico. Bórrala."),
    ("desbloquear", "lexico_ia", 2.5, r"\b(?:desbloque(?:ar|a|an|ando)|liberar (?:el|todo|su) (?:su )?potencial)\b",
     "Calco de «unlock». Di qué permite."),
    ("constante_evolucion", "lexico_ia", 2.0,
     r"\b(?:en|de) constante (?:evolucion|cambio|transformacion)\b|\bsiempre cambiante\b", "Frase vacía."),
    ("transformador", "lexico_ia", 1.5, r"\btransformador(?:a|es|as)\b", "Di qué cambia y para quién."),
    ("vibrante", "lexico_ia", 2.0, r"\bvibrantes?\b", "Adjetivo de folleto."),
    ("fascinante", "lexico_ia", 1.5, r"\bfascinantes?\b", "Muestra por qué interesa."),
    ("meticuloso", "lexico_ia", 2.0, r"\bmeticulos(?:o|a|os|as|amente)\b", "Adjetivo de LLM."),
    ("intrincado", "lexico_ia", 2.0, r"\bintrincad(?:o|a|os|as)\b", "Adjetivo de LLM."),
    ("matizado", "lexico_ia", 1.5, r"\bmatizad(?:o|a|os|as)\b", "Adjetivo de LLM."),
    ("resiliencia", "lexico_ia", 1.25, r"\bresilien(?:cia|te|tes)\b", "Palabra de consultora. Di qué aguantó."),
    ("holistico", "lexico_ia", 2.0, r"\bholistic(?:o|a|os|as)\b", "Palabra de folleto."),
    ("multifacetico", "lexico_ia", 2.0, r"\bmultifacetic(?:o|a|os|as)\b", "Palabra de folleto."),
    ("sinergia", "lexico_ia", 2.0, r"\bsinergias?\b", "Palabra de consultora."),
    ("empoderar", "lexico_ia", 1.5, r"\bempoder(?:ar|amiento|a|an|ado|ada|ados|adas)\b", "Di qué poder concreto ganan."),
    ("robusto", "lexico_ia", 1.5, r"\brobust(?:o|a|os|as)\b", "Calco de «robust». Usa «sólido» o di por qué."),
    ("delicado_equilibrio", "lexico_ia", 2.0, r"\b(?:delicado|fragil|perfecto|justo) equilibrio\b|\bequilibrio (?:delicado|perfecto)\b",
     "Frase hecha."),
    ("huella_imborrable", "lexico_ia", 2.0, r"\bhuella (?:imborrable|indeleble|profunda|duradera)\b", "Frase hecha."),
    ("elevar_experiencia", "lexico_ia", 2.0,
     r"\belev(?:ar|a|an|ando) (?:la|el|tu|su|nuestra|nuestro) (?:experiencia|nivel|estandar|calidad)\b", "Lenguaje de marketing."),
    ("mosaico_crisol", "lexico_ia", 2.0, r"\b(?:un|el) (?:mosaico|crisol|caleidoscopio)\b", "Metáfora de LLM."),
    ("mundo_de_posibilidades", "lexico_ia", 2.5, r"\bun (?:mundo|universo|abanico) de (?:posibilidades|oportunidades)\b",
     "Nombra dos posibilidades concretas."),
    ("en_el_corazon_de", "lexico_ia", 1.5, r"\ben el corazon (?:de|del)\b", "Di «en el centro de» o el lugar exacto."),
    ("pasos_agigantados", "lexico_ia", 1.5, r"\ba pasos agigantados\b", "Da la cifra del avance."),
    ("abrir_puertas", "lexico_ia", 1.5,
     r"\babr(?:e|en|ir|ira|iendo) (?:(?:la|las|nuevas) puertas? (?:a|al|para|de)\b|un abanico|nuevos horizontes)", "Di qué permite."),
    ("futuro_prometedor", "lexico_ia", 2.5,
     r"\bun futuro (?:mas )?(?:justo|sostenible|brillante|prometedor|inclusivo|equitativo|esperanzador|mejor para todos)\b",
     "Cierre de folleto. Termina con un dato o una exigencia."),
    ("sin_precedentes", "lexico_ia", 1.0, r"\bsin precedentes\b", "Compara con el récord anterior o bórralo."),
    ("en_aras_de", "lexico_ia", 1.0, r"\ben aras de\b", "Usa «para»."),
    ("herramienta_poderosa", "lexico_ia", 2.0, r"\b(?:una )?herramienta (?:poderosa|clave|fundamental|esencial|valiosa|indispensable)\b",
     "Di qué hace la herramienta."),
    ("crucial", "lexico_ia", 0.75, r"\bcrucial(?:es)?\b", "«Crucial» suena a traducción. Muestra la consecuencia."),
    ("abordar", "lexico_ia", 0.5, r"\babord(?:ar|ando|e|en|a|an)\b (?:los|las|el|la|este|estos|estas|esta) (?:desafios?|retos?|problemas?|brechas?|necesidades)\b",
     "«Abordar desafíos»: di qué se va a hacer."),
    ("desafios_oportunidades", "lexico_ia", 2.0, r"\b(?:desafios y oportunidades|retos y oportunidades|luces y sombras)\b",
     "Par de folleto. Elige uno y dale contenido."),
    ("fomentar_promover", "lexico_ia", 0.5, r"\b(?:fomentar|promover|impulsar) (?:una cultura|la colaboracion|el dialogo|la innovacion|la participacion)\b",
     "Verbo vago: di la acción concreta."),
    # Metadiscurso y voz de asistente
    ("en_este_articulo", "metadiscurso", 3.0,
     r"\ben (?:este|el presente|esta) (?:articulo|ensayo|texto|post|entrada|columna|informe|nota),? (?:exploraremos|analizaremos|veremos|abordaremos|revisaremos|examinaremos|te contamos|descubriremos)\b",
     "No anuncies lo que viene: hazlo."),
    ("a_continuacion", "metadiscurso", 2.5,
     r"\ba continuacion,? (?:exploraremos|analizaremos|veremos|te presentamos|se presentan|revisaremos|detallamos|te explicamos)\b",
     "No anuncies lo que viene."),
    ("exploremos", "metadiscurso", 2.0, r"\b(?:exploremos|analicemos|veamos) (?:juntos|en detalle|a fondo)\b", "Voz de tutorial."),
    ("pregunta_retorica", "pregunta_retorica", 2.5,
     r"¿(?:y )?(?:el resultado|la respuesta|la clave|el problema|la razon|el motivo|la conclusion|el secreto|lo mejor|lo peor|por que importa|que significa esto|y ahora que|que hay detras|cual es la clave|como lo logro|lo mas interesante|la consecuencia)\?",
     "«¿El resultado?» es tic de LLM. Di el resultado."),
    ("y_es_que", "muletilla", 1.0, r"(?:^|[.\n]\s*)y es que\b", "Muletilla de transición. Bórrala."),
    # Cierres de sermón
    ("solo_asi_podremos", "cierre_sermon", 3.0,
     r"\b(?:solo|unicamente) (?:asi|entonces|de esta manera|de esta forma|de ese modo) (?:podremos|lograremos|sera posible|construiremos|avanzaremos)\b",
     "Moraleja. Cierra con quién debe hacer qué y cuándo."),
    ("futuro_depende", "cierre_sermon", 3.0,
     rf"\bel futuro (?:de|del) {_NF}{{1,50}}?(?:depende|esta en (?:nuestras|sus|tus) manos)\b", "Moraleja. Cierra con un dato."),
    ("en_nuestras_manos", "cierre_sermon", 2.5, r"\besta en (?:nuestras|sus|tus|vuestras) manos\b", "Moraleja."),
    ("juntos_podemos", "cierre_sermon", 3.0, r"\b(?:juntos|juntas|unidos),? (?:podemos|podremos|construiremos|lograremos|haremos)\b",
     "Moraleja de campaña."),
    ("es_hora_de", "cierre_sermon", 2.0, r"\bes (?:hora|momento) de (?:actuar|pasar a la accion|que (?:todos|nos))\b",
     "Di quién debe actuar y cómo."),
    ("camino_largo_pero", "cierre_sermon", 2.5,
     r"\bel (?:camino|desafio|reto) (?:es|sera|no sera) (?:largo|complejo|arduo|facil)[^.\n]{0,40}?,? pero\b", "Moraleja."),
    ("nunca_tan_importante", "cierre_sermon", 2.5,
     r"\b(?:nunca|jamas) (?:ha sido|habia sido|fue) (?:tan|mas) (?:importante|urgente|relevante|necesario|crucial)\b", "Énfasis vacío."),
    ("al_final_del_dia", "cierre_sermon", 1.5, r"\bal final del dia\b", "Calco de «at the end of the day»."),
    ("recordemos_que", "cierre_sermon", 1.0, r"\b(?:recordemos|no olvidemos) que\b", "Tono de sermón."),
    ("todos_tenemos_rol", "cierre_sermon", 2.0, r"\btodos (?:tenemos|jugamos|cumplimos) un (?:papel|rol)\b", "Moraleja."),
    ("tarea_de_todos", "cierre_sermon", 2.0, r"\b(?:es|sera) (?:una )?tarea de todos\b|\bresponsabilidad (?:de todos|compartida)\b",
     "Moraleja. Di quién responde."),
    # --- Segundo anillo (propuestas de Neon 4, pesos ajustados con datos) ---
    ("gerundio_cola", "sintaxis", 1.5,
     r",\s+(?:generando|evidenciando|reflejando|demostrando|consolidando|permitiendo|posicionando|fomentando|impulsando|marcando|reafirmando|subrayando|dejando|creando|provocando|asegurando|garantizando|fortaleciendo|contribuyendo|favoreciendo|afectando)(?:\s+asi)?\b",
     "Gerundio de cola («…, generando…»): corta con punto y di la consecuencia como oración propia."),
    ("lo_que_reformula", "sintaxis", 1.5,
     r",\s+lo (?:que|cual)\s+(?:demuestra|refleja|evidencia|sugiere|plantea|revela|confirma|obliga a|se traduce|deja en (?:claro|evidencia)|pone en (?:duda|jaque|evidencia)|implica|supone|genera|abre la puerta|habla de)\b",
     "Coda «, lo que refleja…»: borra la interpretación o hazla oración aparte con un dato."),
    ("dos_puntos_dramaticos", "sintaxis", 2.0,
     r"(?:^|[.\n]\s*)(?:(?:el|la|su|lo) )?(?:problema|diagnostico|clave|conclusion|resultado|verdad|punto|dilema|paradoja|realidad|desafio|mensaje|cierto|grave|curioso|respuesta|razon|leccion|consecuencia|efecto|trampa|salida)(?:\s+[a-zñ]+){0,3}\s+(?:es|era|fue|parece|resulta)\s+(?:simple|clara?|evidente|sencilla?|uno|una|otro|otra|incomoda?|obvia?|contundente|directa?|doble|conocida?|sabida?|previsible|inevitable|(?:siempre )?la misma)\s*:",
     "Dos puntos dramáticos («La razón es simple:», «Su consecuencia es conocida:»). Di el punto de frente."),
    ("desde_hasta", "sintaxis", 1.0,
     r"\bdesde (?:el|la|los|las|un|una)?\s*[a-zñ]{3,}(?:\s+[a-zñ]{2,}){0,3}\s+hasta (?:el|la|los|las|un|una)?\s*[a-zñ]{3,}(?:\s+[a-zñ]{2,}){0,3},?\s*pasando por\b",
     "Rango de relleno «desde X hasta Y, pasando por Z». Nombra el caso que importa."),
    ("cadena_abstractos", "sintaxis", 1.0,
     r"\b[a-zñ]{3,}(?:cion|ciones|sion|dad|dades|miento|mientos|ncia)\s+de\s+(?:(?:la|el|los|las)\s+)?[a-zñ]{3,}(?:cion|ciones|sion|dad|dades|miento|mientos|ncia)\s+de\s+(?:(?:la|el|los|las)\s+)?[a-zñ]{3,}(?:cion|ciones|sion|dad|dades|miento|mientos|ncia)\b",
     "Cadena de sustantivos abstractos. Di quién hace qué, con un verbo."),
    ("perifrasis_nominal", "sintaxis", 1.0,
     r"\b(?:realiz(?:ar|a|an|o|aron|ando)|efectu(?:ar|a|an|o|aron)|llev(?:ar|a|an|o|aron) a cabo|brind(?:ar|a|an|o|aron))\s+(?:un|una|el|la|los|las)?\s*(?:evaluacion|analisis|revision|implementacion|diagnostico|seguimiento|apoyo|asistencia|mejora|intervencion|gestion|anuncio|aporte)\b",
     "Perífrasis de informe («realizar una evaluación»). Usa el verbo: evaluar."),
    ("sujeto_fantasma", "sintaxis", 0.75,
     r"(?:^|[.!?]\s+|\n)(?:esta|dicha|esa) (?:situacion|realidad|dinamica|tendencia|problematica|coyuntura)\b|(?:^|[.!?]\s+|\n)(?:este|dicho|ese) (?:fenomeno|escenario|panorama)\b",
     "Sujeto fantasma («Esta situación…»). Repite el sustantivo concreto."),
    ("hedging", "postura", 1.0,
     r"\b(?:en cierta medida|de alguna manera|de algun modo|hasta cierto punto|en terminos generales|en lineas generales|podria decirse|cabria pensar|de cierta forma|en cierto sentido)\b",
     "Atenuador vacío. Afirma, o di con precisión qué dato es incierto."),
    ("balance_artificial", "postura", 2.0,
     r"\bpor un lado\b[^.\n]{5,180}\bpor (?:el )?otro(?: lado)?\b|\b(?:tiene|presenta|conlleva) (?:tanto )?(?:ventajas|beneficios) (?:como|y) (?:desventajas|costos|riesgos)\b|\bexisten (?:argumentos|opiniones) (?:validos|divididas)\b",
     "Empate diplomático. En opinión toma partido; reconoce la objeción en una línea y sigue."),
    ("concesion_diplomatica", "postura", 1.5,
     r"\b(?:nadie niega que|si bien es comprensible|es justo reconocer que|sin animo de|sin pretender|conviene aclarar que|es valido (?:reconocer|señalar) que)\b",
     "Disclaimer preventivo. Ve directo a tu punto."),
    ("doblete", "lexico_ia", 1.5,
     r"\b(?:riesgos y beneficios|beneficios y riesgos|avances y retrocesos|aciertos y errores|eficiencia y eficacia|rapida? y eficiente|rapida? y efectiva?|clara? y transparente|real y concreta?|profundo y duradero|solido y sostenible|etico y responsable)\b",
     "Doblete de relleno. Quédate con la palabra precisa."),
    ("impersonal_burocratico", "postura", 1.5,
     r"\b(?:se hace (?:necesario|imperativo|urgente|evidente|imprescindible)|se torna (?:necesario|imperativo|urgente|complejo|dificil)|resulta (?:pertinente|imperioso)|es menester|se busca (?:impulsar|fomentar|promover|garantizar|fortalecer))\b",
     "Impersonal sin responsable. Di quién tiene que hacer qué."),
    ("consolida_como", "lexico_ia", 1.5,
     r"\bse (?:consolid(?:a|an|o)|posicion(?:a|an|o)|perfil(?:a|an|o)|erig(?:e|en|io)) como\b|\bemerg(?:e|en|io) como\b",
     "Verbo de comunicado («se consolida como»). Di el hecho que lo prueba."),
    ("anuncio_estructura", "metadiscurso", 1.5,
     r"\b(?:para (?:entender|comprender)(?: mejor)? (?:esto|este|esta|el|la)\b|hay (?:dos|tres|cuatro|varias) (?:razones|claves|factores|elementos) (?:que explican|detras|centrales)|veamos (?:por que|como|que pasa))",
     "Anuncias la estructura. Hazlo sin anunciarlo."),
    ("cierre_tibio", "cierre_sermon", 2.0,
     r"\b(?:el tiempo dira|queda por ver|el debate (?:sigue|esta|queda) abierto|sera clave (?:observar|ver|seguir)|habra que esperar|solo el tiempo)\b",
     "Cierre tibio. Termina con un dato, un plazo o una consecuencia."),
    ("pregunta_puente", "pregunta_retorica", 1.5,
     r"¿(?:por que (?:ocurre|pasa|sucede|importa)|que (?:implica|significa) (?:esto|todo esto)|como (?:se explica|llegamos a)|estamos (?:dispuestos|preparados)|cual es (?:el fondo|la salida))\b[^?\n]{0,80}\?",
     "Pregunta retórica de transición. Da la explicación de frente."),
    ("frase_lapidaria_final", "cierre_sermon", 1.0,
     r"(?:^|[.!?]\s+)(?:esa es|ahi esta|ese es|esa sera) (?:la|el) (?:verdadera |real )?(?:tarea|leccion|deuda|pregunta|discusion|clave|apuesta|desafio)\.\s*$",
     "Remate lapidario de cierre. Termina con el último dato o argumento."),
    ("cierre_seguira_siendo", "cierre_sermon", 1.5,
     r"\b(?:seguira|sigue|seguiran) siendo (?:un|una|el|la) (?:promesa|deuda|desafio|reto|tarea|espejismo|asignatura|pendiente)\b",
     "Cierre formulario de IA («seguirá siendo una promesa/deuda»). Termina con un plazo, un responsable o un dato concreto."),
    ("linkedin_slop", "metadiscurso", 2.0,
     r"\b(?:hoy (?:les )?quiero compartir|quiero compartir (?:con ustedes|una reflexion|un aprendizaje)|"
     r"hace unos (?:dias|meses|años) (?:me paso algo|aprendi|descubri)|la verdad incomoda|"
     r"si llegaste hasta aqui|dejame saber en (?:los )?comentarios|"
     r"(?:aqui van|les dejo|te dejo) (?:dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|\d{1,2}) (?:aprendizajes|lecciones|claves|consejos|reglas|puntos)|"
     r"me llena de orgullo (?:anunciar|compartir|contar)|(?:muy |profundamente )?honrad[oa] de (?:compartir|anunciar)|"
     r"(?:emocionad[oa]|feliz|orgullos[oa]) de anunciar|te leo en (?:los )?comentarios)\b|"
     r"\bcomenta\s+[\"«“'][^\"»”'\n]{1,30}[\"»”']|¿y tu,? ¿que opinas\?",
     "Fórmula de LinkedIn («Hoy quiero compartir…», «Hace unos años aprendí…», «Comenta…», humblebrag o CTA de carnada). Entra directo al caso o la idea."),
    ("paper_slop", "lexico_ia", 2.5,
     r"\ben la era actual de\b|\babr(?:e|en|ir|ira|iendo) nuevas? avenidas?\b|"
     r"\bllen(?:a|an|ar|ando) un vacio (?:critico|significativo|importante|fundamental|crucial|en la literatura)\b|"
     r"\bhallazgos? (?:revolucionarios?|transformadores?|sin precedentes|innovadores? y transformadores?)\b|"
     r"\bsienta(?:n)? las bases para futuras investigaciones\b|\bsin precedentes en la literatura\b|"
     r"\barroj(?:a|an|ar) (?:nueva )?luz sobre (?:un|el) (?:fenomeno|campo|vacio) (?:poco explorado|complejo|crucial)\b|"
     r"\bcontribu(?:ye|yen|ir) de manera (?:significativa|decisiva|transformadora) a la literatura\b",
     "Cliché académico de LLM («abre nuevas avenidas», «llena un vacío crítico», «hallazgos revolucionarios»). Describe el aporte con precisión empírica."),
    ("x_slop", "metadiscurso", 2.5,
     r"\babro hilo\b|(?:^|\n)\s*hilo\s*:|\bguarda este (?:hilo|post|tuit)\b|"
     r"\b(?:rt si|dale rt|haz rt|retuitea si)\b|\bnadie habla de esto\b|"
     r"\bla verdad que nadie te cuenta\b|\bunpopular opinion\b|\bsigue leyendo\b",
     "Fórmula de clickbait o hilo en X («Abro hilo», «Guarda este hilo», «Dale RT», «Unpopular opinion»). Entra directo a la tesis o al dato."),
    # --- Plantillas inducidas por la Skill (v5: 0,00–0,03 % en 27.028 textos chilenos pre-2022) ---
    ("este_diario_anunciado", "metadiscurso", 2.0,
     r"\beste diario (?:cree|sostiene|plantea|considera|estima|afirma|defiende) que\b",
     "Anuncias la postura del diario («Este diario sostiene que…», 0,00 % en 1.310 editoriales chilenos reales). Afirma la posición directamente."),
    ("objecion_molde", "estructura", 1.5,
     r"(?:^|[.!?]\s+|\n)\s*(?:la objecion mas seria|hay una objecion seria|la objecion de [a-zñ ]{2,35} es conocida|se dira que|se objeta a menudo que|alguien dira que)\b",
     "Molde repetitivo de contraargumento («La objeción más seria…», «Se dirá que…», 0,03 % en prensa chilena). Integra el punto contrario desde un actor o caso real."),
    ("cierre_mientras_seguira", "cierre_sermon", 1.5,
     r"\bmientras (?:eso|esto) no (?:ocurra|cambie|pase|suceda)\b|\bmientras (?:tanto|[^\n.]{5,80}),\s*[^\n.]{3,70}\b(?:va a seguir|van a seguir|vamos a seguir|seguira|seguiran)\b",
     "Cierre de plantilla («Mientras eso no ocurra, … va a seguir…»). Termina en seco con la decisión, el plazo o el hecho concreto."),
    ("eco_consigna", "metadiscurso", 2.0,
     r"\baun asi,?\s*tomo partido\b|\bcon humor seco\b|\bsin caer en el sarcasmo\b|\ben prosa corrida\b",
     "Eco literal de la consigna del encargo («Aun así, tomo partido»). Ejerce el tono o la postura sin anunciarlo."),
    ("debe_dejar_de_ser", "muletilla", 1.0,
     r"\b(?:debe|deben|tiene que|tienen que) dejar de ser\b",
     "Fórmula retórica repetida («debe dejar de ser»). Di qué acción concreta corresponde tomar."),
    ("en_la_misma_linea", "muletilla", 1.0,
     r"(?:^|[.\n]\s*)en (?:la|esa|esta) misma linea\b",
     "Transición de informe («En la misma línea»). Pasa directo al dato siguiente."),
]

REGISTRO = [
    ("vosotros", "peninsular", 2.0, r"\b(?:vosotros|vosotras|vuestro|vuestra|vuestros|vuestras|os)\b", "Usa «ustedes»."),
    ("verbos_vosotros", "peninsular", 2.0,
     r"\b(?:habeis|teneis|sois|estais|podeis|quereis|sabeis|haceis|vais|decis|veis|seais|hagais|tengais)\b", "Usa «ustedes»."),
    ("lexico_peninsular", "peninsular", 1.5,
     r"\b(?:ordenador(?:es)?|movil(?:es)?|zumos?|patatas?|gafas|chaval(?:es)?|guay|mola|currar|curro|aparcar|aparcamiento|grifo|melocoton(?:es)?)\b",
     "Léxico de España: computador, celular, auto, jugo, papas, lentes, estacionar."),
    ("coger", "peninsular", 1.5, r"\bcog(?:er|io|e|en|i|ieron|iendo)\b", "En Chile: tomar, agarrar."),
    ("alquiler", "peninsular", 1.5, r"\balquil(?:er|eres|ar|a|an)\b", "En Chile: arriendo, arrendar."),
    ("lexico_doblaje", "doblaje_neutro", 1.5,
     r"\b(?:platicar|platica|ahorita|computadoras?|chamba|chido|meseros?|frijoles|cacahuates?|aguacates?|rentar|alberca|recamara|elevador|autobus(?:es)?|camion urbano|celular(?:es)? movil)\b",
     "Léxico de México/doblaje: conversar, computador, garzón, porotos, palta, arrendar, ascensor, micro."),
    ("lexico_foraneo_cl", "doblaje_neutro", 1.5,
     r"\b(?:revisaciones?|chequearon|chequeo medico)\b",
     "En español de Chile: «revisiones» (no «revisaciones»), «revisaron»."),
    ("renta_vivienda", "doblaje_neutro", 1.5, r"\brenta (?:de|del|un|una) (?:auto|departamento|casa|vivienda|local)\b|\bpagar (?:la )?renta\b",
     "En Chile: arriendo."),
    ("calco_ingles", "doblaje_neutro", 1.0,
     r"\b(?:aplicar (?:para|a) (?:un|una|el|la) (?:trabajo|puesto|beca)|hacer sentido|hace sentido|tomar lugar|toma lugar|en una base diaria|(?:gasto|costo) de tiempo de cero)\b",
     "Calco del inglés: postular, tener sentido, ocurrir, a diario, sin costo de tiempo."),
    ("lexico_escolar_cl", "doblaje_neutro", 1.0,
     r"\bdocente jefe\b",
     "En Chile se dice «profesor jefe» o «profesora jefe»."),
    ("voseo_rioplatense", "voseo", 2.0, r"\b(?:tenés|podés|sabés|querés|hacés|decís|vos sos|sos un|sos una|mirá|fijate|che)(?![\wáéíóú])",
     "Voseo rioplatense: usa tú o usted."),
    ("caricatura_chilena", "caricatura", 1.5,
     r"\b(?:cachai|cachay|po|sipo|nopo|weon|weona|hueon|huevon|wea|weas|la raja|altiro|bacan|cuatico|queris|sabis|podis|estai|eris)\b",
     "Chilenismo de caricatura: solo dentro de una cita textual."),
]

_COMP_CATALOGO = [(i, c, w, re.compile(rx, re.MULTILINE), a) for i, c, w, rx, a in CATALOGO]
_COMP_REGISTRO = [(i, c, w, re.compile(rx, re.MULTILINE), a) for i, c, w, rx, a in REGISTRO]

_CONECTORES = re.compile(
    r"^(?:[¿¡\"«“(]\s*)?(?:ademas|asimismo|por otro lado|por otra parte|no obstante|en este sentido|en este contexto|"
    r"por lo tanto|por ende|en conclusion|en resumen|en sintesis|finalmente|por ultimo|en primer lugar|en segundo lugar|"
    r"en tercer lugar|de hecho|cabe destacar|es decir|en definitiva|en otras palabras|dicho esto|igualmente|del mismo modo|"
    r"de igual manera|de igual forma|a su vez|en consecuencia|por consiguiente|al mismo tiempo|en ultima instancia|en suma|"
    r"en paralelo|paralelamente|adicionalmente|ahora bien|y es que|en esa linea|en esta linea|en la misma linea|por su parte|sin duda)\b"
)
_RE_TRIADA = re.compile(r"\b[a-zñ]+,\s+[a-zñ]+,?\s+(?:y|e)\s+[a-zñ]+\b")
_RE_MENTE = re.compile(r"\b[a-zñ]{4,}mente\b")
_RE_NOMINAL = re.compile(r"\b[a-zñ]{3,}(?:cion|ciones|sion|siones|miento|mientos|dad|dades|ncia|ncias)\b")
_RE_GERUNDIO = re.compile(r"\b[a-zñ]{3,}(?:ando|iendo|yendo)\b")
_NO_GERUNDIO = frozenset("cuando mando bando blando comando fernando hernando orlando rolando armando".split())
_PRIMERA = re.compile(r"\b(?:yo|me|mi|mis|conmigo|nosotros|nosotras|nuestro|nuestra|nuestros|nuestras|creo|pienso)\b")
_RE_CIFRA = re.compile(r"\d")
_RE_COPULA = re.compile(
    r"\b(?:es|son|fue|fueron|era|eran|sera|seran|seria|serian|sea|sean|"
    r"esta|estan|estuvo|estaba|estaban|resulta|resultan|parece|parecen|constituye|constituyen|representa|representan)\b"
)
_RE_VERBO_ACCION = re.compile(
    r"\b[a-zñ]{3,}(?:aron|ieron|aban|ian|emos|imos)\b|"
    r"\b(?:dijo|explico|señalo|afirmo|nego|pidio|exigio|anuncio|aprobo|rechazo|cerro|abrio|"
    r"subio|bajo|cayo|crecio|perdio|gano|pago|cobro|entro|salio|llego|volvio|quedo|dejo|puso|"
    r"hizo|dio|vio|trajo|llevo|tomo|paso|cambio|creo|lanzo|firmo|voto|ordeno|decidio|resolvio|"
    r"detecto|informo|agrego|advirtio|sostuvo|planteo|propuso|critico|denuncio|acuso|condeno|"
    r"multo|construyo|reparo|instalo|entrego|financio|redujo|aumento|recorto)\b"
)
_RE_ANCLA_CONCRETA = re.compile(
    r"\b(?:\d+(?:[.,]\d+)*|lunes|martes|miercoles|jueves|viernes|sabado|domingo|"
    r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|"
    r"pesos|millones|uf|metros|kilometros|horas|minutos|por ciento)\b"
)
_FAMILIA_COMODIN = frozenset(
    "gestion capacidad institucional institucionalidad estructural gobernanza articulacion "
    "optimizacion implementacion fortalecimiento problematica escenario dinamica desafios "
    "estrategico estrategica transversal sostenible sostenibilidad sinergia eficiencia eficacia "
    "ecosistema panorama enfoque abordaje mecanismos herramientas lineamientos".split()
)

_INGLES = frozenset(
    "the and of with for this that these those is are was were be been being have has had will would should "
    "could from into about which what when where who whose how your our their its it's don't can't just really "
    "feedback insights insight mindset framework stakeholders stakeholder engagement performance workshop "
    "deadline meeting team skills skill challenge challenges supermarket encounters storytelling "
    "phenomenon modifying ammonia onboarding pipeline workflow update roadmap benchmark budget".split()
)
# Terminología técnica/académica estándar en inglés aceptada en papers (calibrada con 353 papers pre-2023 en 11 revistas chilenas).
_INGLES_TECNICO_PAPER = frozenset(
    "benchmark benchmarks baseline baselines transformer transformers prompt prompts token tokens "
    "logit logits p-value dataset datasets framework frameworks recall precision clustering cluster clusters "
    "overfitting underfitting embedding embeddings pipeline pipelines workflow workflows dropout bootstrap "
    "quantile quantiles spillover spillovers shock shocks pass-through placebo placebos panel panels "
    "proxy proxies spread spreads yield yields scoring ranking rankings performance software softwares hardware "
    "web online offline test stock stocks boom marketing burnout commodities stakeholders stakeholder feedback "
    "kit peak lobby blog queer spss buffer holding outsourcing policy bullying gap target accountability offset "
    "top-down bottom-up start-ups input inputs output outputs random forest boosting bagging kernel gradient "
    "attention encoder decoder fine-tuning pretraining zero-shot few-shot perplexity entropy softmax sigmoid "
    "probit tobit lasso ridge spline splines bandwidth heteroscedasticity endogeneity outlier outliers cutoff "
    "threshold trade-off tradeoff default defaults hedge hedging swap swaps rating ratings leverage "
    "markup markups crowding-out lock-in screening follow-up cohort washout crossover endpoint endpoints "
    "biomarker biomarkers assay corpus metadata bias variance residual residuals likelihood posterior prior "
    "bayesian markov anova manova ancova arima garch ols gls gmm rdd psm pca svd roc auc rmse mae mse mape "
    "aic bic vif icc kappa cronbach preprint preprints phenomenon modifying ammonia budget".split()
)
_RE_OTRO_ALFABETO_PAPER = re.compile(
    "[Ͱ-Ͽ]{3,}|[Ѐ-ӿ֐-׿؀-ۿऀ-ॿ฀-๿぀-ヿ㐀-䶿"
    "一-鿿가-힯＀-￯]"
)
_RE_GLOSA_DIDACTICA = re.compile(
    r"\b(?:es decir,|dicho de otro modo|dicho de otra manera|dicho en otras palabras|"
    r"esto significa que|eso significa que|lo anterior significa que|en otras palabras|"
    r"en terminos simples|en terminos sencillos|en palabras simples|para decirlo simple)\b"
)
_RE_CIERRE_SIMETRICO = re.compile(
    r"\bno basta con [^.;\n]{4,95}[;,]\s*(?:tambien |ademas )?(?:se requiere|se necesita|hace falta|hay que|es necesario|debe|deben)\b|"
    r"\bsi [^.;\n]{5,95}[,;]\s*(?:entonces )?[^.;\n]{5,95}[.;]\s*(?:si no|de lo contrario|en caso contrario|si ocurre lo contrario)\b|"
    r"\bsin [^.;\n]{3,45} no hay [^.;\n]{3,45}[,;]\s*y sin [^.;\n]{3,45} no hay\b"
)
_RE_EDITORIAL_1P = re.compile(
    r"\b(?:nosotros|nosotras|creemos(?: firmemente)?|pensamos|consideramos|sostenemos|afirmamos|"
    r"proponemos|exigimos|pedimos|firmamos|suscribimos|nos dirigimos|nos parece|nos preocupa|"
    r"nos convoca|nos comprometemos|nuestra carta|nuestro manifiesto|nuestra declaracion|"
    r"nuestro llamado|nuestro reclamo|yo creo|yo pienso|como firmantes)\b"
)
_RE_HASHTAG = re.compile(r"(?<!\w)#[A-Za-zÁÉÍÓÚÑáéíóúñ][A-Za-zÁÉÍÓÚÑáéíóúñ0-9_]{1,}")
_RE_DOI = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
_NO_AUTOR_CITA = frozenset(
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre "
    "chile santiago valparaiso concepcion temuco antofagasta talca chillan valdivia osorno "
    "region pais mundo america europa latinoamerica ano año anos años periodo período censo "
    "ley decreto reforma crisis pandemia encuesta estudio informe tabla figura grafico cuadro "
    "capitulo seccion anexo muestra datos resultados modelo indice tasa serie version edicion "
    "trimestre semestre semana mes dia lunes martes miercoles jueves viernes sabado domingo "
    "en desde entre durante segun para como aunque tras hasta con sin sobre mediante bajo ante "
    "considerando siguiendo usando aplicando utilizando estimando analizando evaluando".split()
)
_RE_OTRO_ALFABETO = re.compile(
    "[Ͱ-ϿЀ-ӿ֐-׿؀-ۿऀ-ॿ฀-๿぀-ヿ㐀-䶿"
    "一-鿿가-힯＀-￯]"
)
_RE_EMOJI = re.compile("[\U0001F300-\U0001FAFF\U0001F000-\U0001F2FF☀-➿⬀-⯿←-⇿]")
_RE_TITULO_MD = re.compile(r"^\s{0,3}#{1,6}\s+\S", re.MULTILINE)
_RE_NEGRITA = re.compile(r"\*\*[^*\n]+\*\*|__[^_\n]+__")
_RE_VINETA = re.compile(r"^\s*(?:[-*•▪◦]|\d{1,2}[.)])\s+\S", re.MULTILINE)
_RE_SEPARADOR = re.compile(r"^\s*(?:\*\s*\*\s*\*|-{3,}|_{3,})\s*$", re.MULTILINE)
_RE_RAYA = re.compile(r"—|\s–\s")
_RE_VOZ_ASISTENTE = re.compile(
    r"\A\s*(?:¡?claro(?: que si)?[!,.]|¡?por supuesto[!,.]|¡?con gusto[!,.]|¡?(?:excelente|buena|gran) pregunta)|"
    r"(?:^|[\n.!¡]\s*)(?:aqui (?:tienes|te dejo|esta (?:el|la|tu) (?:texto|columna|nota|correo|borrador|version))\b|"
    r"a continuacion te (?:presento|dejo|comparto)|te comparto (?:el|la|una|un)\b)|"
    r"\bespero que (?:esto|este|esta|estas|estos|la|el)(?: [a-zñ]+)? (?:te|le|les) (?:sea|sirva|ayude|resulte)|"
    r"\bsi (?:quieres|necesitas|deseas|prefieres),? (?:puedo|te puedo)\b|\b¿?(?:te gustaria|quieres) que (?:lo|la|le|te) (?:ajuste|cambie|acorte|alargue|adapte)|"
    r"\bno dudes en\b|\bcomo (?:modelo de lenguaje|una ia|asistente)\b|(?:^|\n)\s*\(?\s*nota(?: del (?:autor|editor|redactor))?:\s|\(?\b(?:recuento|conteo) de palabras\b|\(\s*\d{2,4} palabras\s*\)|"
    r"(?:^|\n)\s*(?:¿(?:te|le) (?:gustaria|sirve) que (?:te|le|lo|la)|si (?:quieres|necesitas)[^\n]{0,60}(?:te (?:puedo|ayudo)|puedo (?:ayudarte|prepararte|armarte)))[^\n]*$"
)
_RE_FIRMA = re.compile(
    r"(?:^|\n)\s*(?:(?:Por|POR|Escrito por):?\s+[A-ZÁÉÍÓÚÑ][^\n.]{2,60}$|"
    r"(?i:(?:lee|leer|ver) tambi[eé]n\b|sigue leyendo\b|te puede interesar\b|esta columna fue escrita por\b|\(?\*?el autor es\b))",
    re.MULTILINE,
)
_RE_COMILLAS = re.compile(r"[\"“«]([^\"”»\n]{3,400})[\"”»]")


# ---------------------------------------------------------------------------
# Rasgos para la firma estadística
# ---------------------------------------------------------------------------

DESCRIPCION_RASGOS = {
    "cv_oracion": ("variación del largo de oraciones (CV)",
                   "Alterna largos: mete oraciones de 4-8 palabras entre las de 25-35.",
                   "Hay saltos de largo extremos; algunas oraciones parecen fragmentos sueltos."),
    "frac_cortas": ("proporción de oraciones de ≤7 palabras",
                    "Agrega oraciones cortas (≤7 palabras) para el golpe: «Nadie respondió.»",
                    "Demasiadas oraciones telegráficas; une algunas."),
    "frac_largas": ("proporción de oraciones de ≥35 palabras",
                    "Permite alguna oración larga y bien subordinada que desarrolle una idea.",
                    "Hay muchas oraciones de más de 35 palabras; corta algunas."),
    "media_oracion": ("palabras por oración (media)",
                      "Las oraciones son cortas en promedio; desarrolla algunas ideas con subordinadas.",
                      "Las oraciones son largas en promedio; corta las que tengan más de una idea."),
    "cv_parrafo": ("variación del largo de párrafos (CV)",
                   "Los párrafos miden casi lo mismo: alterna párrafos de una o dos oraciones con otros de cuatro o cinco (sin párrafos-eslogan de una frase corta).",
                   "Los párrafos son muy dispares; revisa si alguno es un bloque o un fragmento suelto."),
    "oraciones_parrafo": ("oraciones por párrafo (media)",
                          "Muchos párrafos de una sola oración: es una lista disfrazada. Junta ideas.",
                          "Párrafos muy cargados; divide el más largo."),
    "comas_oracion": ("comas por oración",
                      "Prosa demasiado lineal; la prensa chilena subordina más (incisos, aposiciones).",
                      "Demasiadas comas por oración: oraciones enumerativas. Corta o simplifica."),
    "dos_puntos_100": ("dos puntos por 100 palabras",
                       "", "Abusas de los dos puntos dramáticos («La razón: …»). Usa punto o «porque»."),
    "punto_coma_100": ("punto y coma por 100 palabras", "", "Demasiado punto y coma; usa punto seguido."),
    "rayas_100": ("rayas (—) por 100 palabras", "", "Rayas como paréntesis: tic de LLM. Usa comas o una oración nueva."),
    "parentesis_100": ("paréntesis por 100 palabras",
                       "La prensa humana usa paréntesis para siglas y precisiones: «(Fonasa)», «(2019)».", ""),
    "comillas_100": ("comillas por 100 palabras",
                     "Cita textual con comillas y atribución («dijo»), si la pauta trae citas.", ""),
    "preguntas_100": ("preguntas por 100 palabras", "", "Demasiadas preguntas retóricas; afirma."),
    "mattr": ("diversidad léxica (MATTR)",
              "Repites palabras; busca el término preciso en vez del comodín.",
              ""),
    "mente_100": ("adverbios en -mente por 100 palabras", "",
                  "Sobran adverbios en -mente (claramente, significativamente…). Bórralos o cuantifica."),
    "nominal_100": ("nominalizaciones (-ción, -miento, -dad) por 100 palabras", "",
                    "Prosa sustantivada («la implementación de la optimización»). Usa verbos: «implementar»."),
    "gerundio_100": ("gerundios por 100 palabras", "", "Gerundios encadenados («…, generando…, permitiendo…»). Usa verbos conjugados."),
    "conectores_inicio": ("oraciones que parten con conector", "",
                          "Muchas oraciones parten con «Además», «Asimismo», «Por otro lado». Bórralos."),
    "triadas_100": ("enumeraciones de tres (X, Y y Z) por 100 palabras", "",
                    "Muchas tríadas «X, Y y Z»: elige el elemento que importa y dale contenido."),
    "cifras_100": ("cifras por 100 palabras",
                   "Faltan datos concretos: fechas, montos, porcentajes de la pauta. Úsalos (sin inventar).", ""),
    "propios_100": ("nombres propios por 100 palabras",
                    "Faltan nombres propios: personas, comunas, instituciones de la pauta. Lo abstracto delata.", ""),
    "diversidad_inicios": ("variedad de la primera palabra de cada oración",
                           "Muchas oraciones empiezan igual; varía la entrada (sujeto, complemento, cifra, cita).", ""),
    "lexico_ia": ("vocabulario con sabor a LLM (log-odds)", "",
                  "Vocabulario típico de LLM (ver palabras marcadas). Cámbialas por palabras corrientes."),
    "primera_persona_100": ("primera persona por 100 palabras", "", ""),
    "inicio_articulo": ("oraciones que parten con artículo (El/La/Los/Las/Un/Una)", "",
                        "Demasiadas oraciones parten con «El…/La…». Abre algunas con complemento: «En marzo…», «Por eso…», «Según…», «Desde 2019…»."),
    "inicio_complemento": ("oraciones que parten con preposición o complemento",
                           "Abre más oraciones con un complemento («En Temuco…», «Por la tarde…», «A fines de mayo…»), como la prensa chilena.", ""),
}
_ARTICULOS_INICIO = frozenset("el la los las un una unos unas".split())
_PREPOS_INICIO = frozenset("en por de a con desde tras hasta para segun sin entre durante ante sobre bajo al del".split())


def _media(xs):
    return sum(xs) / len(xs) if xs else 0.0


def _desv(xs):
    if len(xs) < 2:
        return 0.0
    m = _media(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs))


def _tokens_lexico(plegado):
    return re.findall(r"[a-zñ]+", plegado)


def _contar_dos_puntos(normal, permitir_markdown=False):
    """Dos puntos de prosa: excluye horas (8:30), encabezados, saludo, citas, listas y rótulos de minuta."""
    lineas = [l for l in normal.strip().splitlines()
              if l.strip() and not re.match(r"\s*(?:\*\*|[-*•]\s*)?(?:asunto|re|para|de|fecha|objetivo|asistentes|tema|ticket|responsable|plazo|impacto|acuerdos|acciones|estado)\b[^:\n]{0,25}:", l, re.I)]
    if lineas and lineas[0].rstrip().endswith(":") and len(lineas[0].split()) <= 6:
        lineas = lineas[1:]
    cuerpo = "\n".join(lineas)
    total = 0
    for m in re.finditer(r"(?<!\d):|:(?!\d)", cuerpo):
        ini_linea = cuerpo.rfind("\n", 0, m.start()) + 1
        antes = cuerpo[ini_linea : m.start()]
        # En minutas con markdown, ignorar rótulos en negrita, inicio de viñeta o campos («Responsable:», «Plazo:»)
        if permitir_markdown and (
            (re.match(r"\s*(?:[-*•]\s+|\*\*|\#{1,3}\s+)", antes) and len(antes.split()) <= 6)
            or re.search(r"\b(?:responsable|plazo|fecha|estado|impacto|objetivo|acuerdos|acciones|ticket|motivo|causa)\s*$", antes, re.I)
        ):
            continue
        pos = m.end()
        despues = cuerpo[pos : pos + 160]
        # Cita textual directa: dijo: "…" / señaló: «…»
        if re.match(r"\s*[\"«“]", despues):
            continue
        # Lista en bloque: :\n- item / :\n1. item
        if re.match(r"[ \t]*\n\s*(?:[-*•▪◦]|\d{1,2}[.)])\s+\S", despues):
            continue
        # Enumeración real en línea (al menos 3 elementos: A, B y C)
        linea_resto = despues.split("\n", 1)[0].split(".", 1)[0]
        if re.search(r",\s*[^,]{2,60}\s+(?:y|e|o|u)\s+\S", linea_resto):
            continue
        total += 1
    return total


def extraer_rasgos(texto, excluir_lexico=None, permitir_markdown=False):
    """Rasgos estilométricos independientes del largo. Devuelve dict[str, float].

    ``excluir_lexico``: palabras que no cuentan como léxico de LLM (las que impuso la pauta)."""
    normal = unicodedata.normalize("NFC", texto)
    pleg = plegar(normal)
    parrafos = dividir_parrafos(normal)
    oraciones = dividir_oraciones(normal)
    tokens = tokenizar(normal)
    n = max(len(tokens), 1)
    por100 = 100.0 / max(n, 30)
    largos = [len(tokenizar(o)) for o in oraciones]
    largos = [x for x in largos if x > 0] or [n]
    k = 3.0
    cv = _desv(largos) / _media(largos) if _media(largos) else 0.0
    cv = (len(largos) * cv + k * 0.55) / (len(largos) + k)
    lp = [len(tokenizar(p)) for p in parrafos] or [n]
    cvp = _desv(lp) / _media(lp) if len(lp) >= 3 and _media(lp) else 0.45
    no = max(len(oraciones), 1)
    primeras = [plegar(tokenizar(o)[0]) for o in oraciones if tokenizar(o)]
    # Nombres propios: palabra con mayúscula inicial que no abre oración.
    propios = 0
    for o in oraciones:
        palabras = re.findall(r"[^\W\d_]+", o)
        propios += sum(1 for w in palabras[1:] if w[0].isupper() and not w.isupper())
    lex = CALIBRACION.get("lexico") or {}
    toks_lex = [t for t in _tokens_lexico(pleg) if not excluir_lexico or t not in excluir_lexico]
    lex_suma = sum(lex.get(t, 0.0) for t in toks_lex)
    gerundios = [g for g in _RE_GERUNDIO.findall(pleg) if g not in _NO_GERUNDIO]
    copulas = len(_RE_COPULA.findall(pleg))
    acciones = len(_RE_VERBO_ACCION.findall(pleg))
    texto_rayas = normal
    if permitir_markdown:
        lineas_n = normal.splitlines()
        if len(lineas_n) > 1 and len(lineas_n[0].split()) <= 12:
            texto_rayas = "\n".join(lineas_n[1:])
    return {
        "cv_oracion": cv,
        "frac_cortas": sum(1 for x in largos if x <= 7) / len(largos),
        "frac_largas": sum(1 for x in largos if x >= 35) / len(largos),
        "media_oracion": _media(largos),
        "cv_parrafo": cvp,
        "oraciones_parrafo": no / max(len(parrafos), 1),
        "comas_oracion": normal.count(",") / no,
        "dos_puntos_100": _contar_dos_puntos(normal, permitir_markdown=permitir_markdown) * por100,
        "punto_coma_100": normal.count(";") * por100,
        "rayas_100": len(_RE_RAYA.findall(texto_rayas)) * por100,
        "parentesis_100": normal.count("(") * por100,
        "comillas_100": len(_RE_COMILLAS.findall(normal)) * por100,
        "preguntas_100": normal.count("?") * por100,
        "mattr": mattr(tokens),
        "mente_100": len(_RE_MENTE.findall(pleg)) * por100,
        "nominal_100": len(_RE_NOMINAL.findall(pleg)) * por100,
        "gerundio_100": len(gerundios) * por100,
        "conectores_inicio": sum(1 for o in oraciones if _CONECTORES.search(plegar(o))) / no,
        "triadas_100": len(_RE_TRIADA.findall(pleg)) * por100,
        "cifras_100": len(re.findall(r"\d+(?:[.,]\d+)*", normal)) * por100,
        "propios_100": propios * por100,
        "diversidad_inicios": len(set(primeras)) / max(len(primeras), 1),
        "lexico_ia": lex_suma * por100,
        "primera_persona_100": len(_PRIMERA.findall(pleg)) * por100,
        "inicio_articulo": sum(1 for w in primeras if w in _ARTICULOS_INICIO) / max(len(primeras), 1),
        "inicio_complemento": sum(1 for w in primeras if w in _PREPOS_INICIO) / max(len(primeras), 1),
        "ratio_accion_copula": acciones / max(copulas, 1),
        "anclas_100": len(_RE_ANCLA_CONCRETA.findall(pleg)) * por100,
    }


def _sigmoide(x):
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


_RASGOS_CAP_GOODHART = frozenset({"mente_100", "punto_coma_100", "triadas_100", "preguntas_100", "inicio_articulo"})


def firma_estadistica(rasgos, neutros=(), perfil="prensa"):
    """Probabilidad de prosa humana según el modelo calibrado y aporte de cada rasgo.

    ``neutros``: rasgos que no pueden restar (p. ej. comillas si la pauta no trae citas).
    ``perfil``: subgénero empírico (noticia, columna, editorial o prensa) para bandas p10–p90."""
    modelo = CALIBRACION.get("rasgos") or {}
    if not modelo:
        return 0.5, []
    bandas = PERFILES_GENERO.get(perfil) or {}
    logit = float(CALIBRACION.get("intercepto", 0.0))
    aportes = []
    for nombre, prm in modelo.items():
        x = rasgos.get(nombre, prm["media"])
        if "techo" in prm:
            x = min(x, prm["techo"])
        z = (x - prm["media"]) / prm["desv"] if prm["desv"] else 0.0
        z = max(-4.0, min(4.0, z))
        a = prm["peso"] * z
        p10, p90 = bandas.get(nombre, (prm.get("p10"), prm.get("p90")))
        # Anti-Goodhart: acotar el aporte positivo en los rasgos superficiales explotables
        # cuando superan [p10, p90] (ráfagas artificiales de -mente, punto y coma, tríadas o 0 artículos).
        if nombre in _RASGOS_CAP_GOODHART and a > 0 and p10 is not None and p90 is not None and prm["desv"]:
            if prm["peso"] > 0 and x > p90:
                z_cap = max(-4.0, min(4.0, (p90 - prm["media"]) / prm["desv"]))
                a = prm["peso"] * z_cap
            elif prm["peso"] < 0 and x < p10:
                z_cap = max(-4.0, min(4.0, (p10 - prm["media"]) / prm["desv"]))
                a = prm["peso"] * z_cap
        if nombre in neutros and a < 0:
            a = 0.0
        elif p10 is not None and p90 is not None and p10 <= x <= p90 and a < 0 and perfil in PERFILES_GENERO:
            # Dentro del rango p10–p90 real de ese subgénero chileno (p. ej. párrafos más largos en columna):
            # no penalizar por diferir del promedio agregado de prensa.
            a *= 0.25
        logit += a
        aportes.append({"rasgo": nombre, "valor": round(x, 3), "z": round(z, 2), "aporte": round(a, 3),
                        "humano_p10": p10, "humano_p90": p90})
    aportes.sort(key=lambda d: d["aporte"])
    return _sigmoide(logit), aportes


# ---------------------------------------------------------------------------
# Fidelidad contra la pauta
# ---------------------------------------------------------------------------

_UNIDADES_ES = {
    "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
    "seis": 6, "siete": 7, "ocho": 8, "nueve": 9,
}
_ESPECIALES_ES = {
    "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15,
    "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19,
    "veinte": 20, "veintiun": 21, "veintiuno": 21, "veintiuna": 21, "veintidos": 22,
    "veintitres": 23, "veinticuatro": 24, "veinticinco": 25, "veintiseis": 26,
    "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
}
_DECENAS_ES = {
    "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60,
    "setenta": 70, "ochenta": 80, "noventa": 90,
}
_CENTENAS_ES = {
    "cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200,
    "trescientos": 300, "trescientas": 300, "cuatrocientos": 400, "cuatrocientas": 400,
    "quinientos": 500, "quinientas": 500, "seiscientos": 600, "seiscientas": 600,
    "setecientos": 700, "setecientas": 700, "ochocientos": 800, "ochocientas": 800,
    "novecientos": 900, "novecientas": 900,
}
_PALABRAS_NUM = (
    set(_UNIDADES_ES) | set(_ESPECIALES_ES) | set(_DECENAS_ES) | set(_CENTENAS_ES)
    | {"mil", "millon", "millones", "medio"}
)
_RE_TOKEN_POS = re.compile(r"[a-zñ]+")


def _parsear_bloque_num(toks):
    """Convierte una secuencia de palabras numéricas plegadas a entero, o None si no es cifra válida."""
    if not toks:
        return None
    if toks == ["medio", "millon"]:
        return 500_000
    if "medio" in toks:
        return None
    # Evitar solo "un"/"una" o artículos sueltos; números <10 sí se parsean aquí y se filtran fuera.
    if len(toks) == 1 and toks[0] in ("un", "una", "uno"):
        return None
    total = 0
    actual = 0
    usado = False
    i = 0
    while i < len(toks):
        w = toks[i]
        if w == "y":
            if i == 0 or i == len(toks) - 1 or toks[i - 1] not in _DECENAS_ES or toks[i + 1] not in _UNIDADES_ES:
                return None
            i += 1
            continue
        if w in _CENTENAS_ES:
            if w == "cien" and i + 1 < len(toks) and toks[i + 1] not in ("mil", "millon", "millones"):
                return None
            actual += _CENTENAS_ES[w]
            usado = True
        elif w in _DECENAS_ES:
            actual += _DECENAS_ES[w]
            usado = True
        elif w in _ESPECIALES_ES:
            actual += _ESPECIALES_ES[w]
            usado = True
        elif w in _UNIDADES_ES:
            actual += _UNIDADES_ES[w]
            usado = True
        elif w == "mil":
            actual = (actual or 1) * 1000
            total += actual
            actual = 0
            usado = True
        elif w in ("millon", "millones"):
            if actual == 0:
                return None
            total += actual * 1_000_000
            actual = 0
            usado = True
        else:
            return None
        i += 1
    return (total + actual) if usado else None


def _numeros_en_palabras(texto):
    """Encuentra cifras escritas en palabras en ``texto``: lista de (valor_str, bruto, ini, fin)."""
    pleg = plegar(texto)
    toks = [(m.group(), m.start(), m.end()) for m in _RE_TOKEN_POS.finditer(pleg)]
    salida = []
    i = 0
    n = len(toks)
    while i < n:
        w, ini, fin = toks[i]
        if w not in _PALABRAS_NUM:
            i += 1
            continue
        # Recoger secuencia contigua de palabras numéricas (y conector "y" entre decena y unidad).
        j = i
        while j < n:
            wj = toks[j][0]
            if j > i and re.search(r"[,.;:!?\n]", texto[toks[j - 1][2] : toks[j][1]]):
                break
            if wj in _PALABRAS_NUM:
                j += 1
            elif wj == "y" and j > i and toks[j - 1][0] in _DECENAS_ES and j + 1 < n and toks[j + 1][0] in _UNIDADES_ES:
                j += 1
            else:
                break
        palabras = [toks[k][0] for k in range(i, j)]
        # Si parte con "un"/"una" sin multiplicador ("un dos" o "una sola"), avanzar.
        if palabras and palabras[0] in ("un", "una") and not any(x in ("mil", "millon", "millones") for x in palabras):
            i += 1
            continue
        val = _parsear_bloque_num(palabras)
        if val is not None:
            a, b = toks[i][1], toks[j - 1][2]
            salida.append((str(val), texto[a:b], a, b))
            i = j
        else:
            i += 1
    return salida


_INICIO_ORACION_COMUN = frozenset(
    "el la los las en un una unos unas por para con sin sobre entre hasta desde tras ante segun durante "
    "mientras aunque pero ademas tambien solo ayer hoy mañana ahora luego despues antes si no ni que quien "
    "quienes esta este estas estos ese esa esos esas su sus mi mis nuestro nuestra todos todas cada otro otra "
    "estimado estimada estimados estimadas hola buenos buenas saludos atentamente asunto de fecha objetivo "
    "resumen acuerdos pendientes equipo cliente quienes aqui alli donde cuando como porque".split()
)
_PREFIJOS_ENTIDAD = frozenset(
    "municipalidad municipio ministerio seremi secretaria ministerial gobierno servicio hospital clinica universidad instituto "
    "escuela colegio liceo corte tribunal juzgado direccion subsecretaria superintendencia oficina unidad "
    "area equipo equipos gerencia comite consejo centro calle avenida pasaje villa poblacion sector comuna region "
    "provincia ciudad lago rio ruta caleta feria parque plaza museo biblioteca banco asociacion sindicato "
    "fundacion corporacion cooperativa empresa compania compañía agencia camara junta club don doña sr sra "
    "dr dra san santa santo general nacional regional metropolitana metropolitano publico publica chile "
    "chilena chileno norte sur este oeste central nuevo nueva alto alta bajo baja puerto cuarto tercer "
    "segundo primero quinto sexto septimo octavo noveno decimo oral penal apelaciones trabajo salud vivienda "
    "educacion transportes hacienda interior energia medio ambiente obras publicas".split()
)
_ENTIDADES_COMUNES_CL = frozenset(
    "clave unica registro civil impuestos internos diario oficial poder judicial ministerio publico "
    "carabineros contraloria banco central tesoreria fonasa isapre senapred conaf sernac onemi vialidad "
    "junaeb metro santiago fiestas patrias semana santa año nuevo lunes martes miercoles jueves viernes "
    "sabado domingo enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre "
    "chile valparaiso concepcion antofagasta temuco valdivia serena arica iquique copiapo talca chillan "
    "osorno puerto montt coyhaique punta arenas rancagua curico linares ovalle quilpue viña del mar".split()
)
_RE_ENTIDAD = re.compile(
    r"\b([A-ZÁÉÍÓÚÑ][a-záéíóúñü]{2,}(?:(?:\s+(?:de|del|la|las|los|y|en|al)){0,2}\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñü]{2,}){1,4})\b"
)


def _revisar_entidades(texto, pleg_pauta):
    """Detecta nombres propios compuestos (personas, instituciones, lugares) ausentes de la pauta."""
    problemas = []
    vistas = set()
    sin_citas = enmascarar_citas(texto)
    for m in _RE_ENTIDAD.finditer(sin_citas):
        bruto = m.group(1)
        # Si está al inicio de oración/línea y la primera palabra es común ("Según Carlos Méndez"), recortarla.
        previo = sin_citas[max(0, m.start() - 3) : m.start()]
        al_inicio = m.start() == 0 or bool(re.search(r"[.!?\n]\s*$", previo))
        partes = bruto.split()
        if al_inicio and plegar(partes[0]) in _INICIO_ORACION_COMUN:
            partes = partes[1:]
            # Quitar conectores que queden al frente ("de", "la"...)
            while partes and partes[0][0].islower():
                partes = partes[1:]
            if sum(1 for p in partes if p[0].isupper()) < 2:
                continue
        elif al_inicio:
            # Al inicio de oración la primera palabra lleva mayúscula por gramática: si el resto ya está
            # en la pauta o es genérico («Será la Corte de Apelaciones», «Equipos de Vialidad»), no alertar.
            resto_cap = [plegar(p) for p in partes[1:] if p[0].isupper() and len(p) >= 3]
            if resto_cap and all(
                t in _PREFIJOS_ENTIDAD or t in _ENTIDADES_COMUNES_CL or re.search(rf"\b{re.escape(t)}\b", pleg_pauta)
                for t in resto_cap
            ):
                continue
        entidad = " ".join(partes)
        ent_pleg = plegar(entidad)
        if ent_pleg in vistas or ent_pleg in pleg_pauta:
            continue
        toks_cap = [plegar(p) for p in partes if p[0].isupper() and len(p) >= 3]
        distintivos = [t for t in toks_cap if t not in _PREFIJOS_ENTIDAD and t not in _ENTIDADES_COMUNES_CL]
        if not distintivos:
            continue
        ausentes = [t for t in distintivos if not re.search(rf"\b{re.escape(t)}\b", pleg_pauta)]
        # Exigir que todos los tokens distintivos falten en la pauta (evita falsos positivos por variantes)
        # o que sea un nombre de 2 palabras donde el apellido falta.
        es_nombre_persona = len(toks_cap) == 2 and len(distintivos) == 2
        if len(ausentes) == len(distintivos) or (es_nombre_persona and distintivos[-1] in ausentes):
            vistas.add(ent_pleg)
            problemas.append({
                "tipo": "entidad_no_en_pauta",
                "entidad": entidad,
                "linea": _linea_de(texto, m.start()),
                "fragmento": _fragmento(texto, m.start(), m.end()),
                "penalizacion": 3.5,
                "consejo": f"La entidad «{entidad}» no aparece en la pauta. Si es un dato o nombre inventado, bórralo.",
            })
    return problemas


def _normalizar_numero(bruto):
    if re.match(r"^0[.,]\d+$", bruto):
        limpio = bruto.replace(",", ".")
    else:
        limpio = re.sub(r"[.,](?=\d{3}(?:\D|$))", "", bruto).replace(",", ".")
    if "." in limpio:
        limpio = limpio.rstrip("0").rstrip(".")
    return limpio


def _numeros(texto):
    """Cifras normalizadas; «200 mil» y «640 millones» también cuentan como 200000 y 640000000."""
    salida = set()
    for m in re.finditer(r"(\d+(?:[.,]\d+)*)(\s+(?:mil millones|mil|millones|millon))?\b", texto):
        base = _normalizar_numero(m.group(1))
        salida.add(base)
        escala = (m.group(2) or "").strip()
        if escala:
            factor = {"mil": 1e3, "millones": 1e6, "millon": 1e6, "mil millones": 1e9}[escala]
            try:
                salida.add(str(int(round(float(base) * factor))))
            except ValueError:
                pass
    for val, _bruto, _a, _b in _numeros_en_palabras(texto):
        salida.add(val)
    return salida


_GENEROS_FIDELIDAD_ENTIDADES = frozenset({"noticia", "reportaje", "correo", "reescritura", "comunicado", "minuta"})

_PATRONES_INVENCION_SIN_CIFRAS = [
    (re.compile(r"\bsegun (?:antecedentes|fuentes) (?:municipales|oficiales|recabados|disponibles|locales|cercanas)\b"),
     "Atribución genérica inventada («según antecedentes municipales»). Atribuye solo a la fuente nombrada en la pauta."),
    (re.compile(r"\b(?:datos bancarios|cuenta bancaria|matricula gratuita|requisitos adicionales|canales oficiales de aviso)\b"),
     "Procedimiento o beneficio que no consta en la pauta. Si la pauta no lo menciona, bórralo."),
    (re.compile(r"\b(?:se habilitaran estanques|camiones aljibe|trabajos en curso|se repondra (?:de manera|en forma) gradual)\b"),
     "Medida operativa no anunciada en la pauta. Bórrala si no está explícita."),
    (re.compile(r"\b(?:la convocatoria crece cada año|crece año a año|la mayoria de los (?:establecimientos|vecinos|usuarios|clientes))\b"),
     "Tendencia o generalización sin respaldo en la pauta. Bórrala."),
]

_RE_LARGO_INSTRUCCION = re.compile(
    r"(?:(?:entre|de)\s+)?\d+\s*(?:y|a|-|–)\s*\d+\s+(?:palabras|viñetas|lineas|parrafos|puntos|oraciones)|"
    r"\b(?:unas?|aprox\.?|aproximadamente|alrededor de|cerca de|(?:de\s+)?maximo|(?:de\s+)?minimo|hasta|menos de|no mas de|"
    r"(?:extension|largo|longitud)(?:\s+(?:aproximada|objetivo|sugerida|pedida|estimada))?\s*:?\s*(?:unas?|de|entre)?)\s*\d+\s*(?:a\s*\d+\s*)?palabras(?:\s*\([^)]{0,20}\))?|"
    r"\b\d{2,4}\s+palabras(?:\s*\(±?\s*\d+\s*%\))?|"
    r"±\s*\d+\s*%",
    re.I,
)
_SIGLAS_COMUNES_CL = frozenset(
    "UF UTM IVA PDF CLP USD SII INE ISP MOP RUT RUN SLA API URL CSV FAQ AM PM RM CL AFP IPS FONASA SERNAC CONAF SENAPRED PAES TLS LED".split()
)
_RE_SIGLA_PAREN = re.compile(r"\(([A-ZÁÉÍÓÚÑ]{2,6})\)")
_RE_TUTEO_TRATO = re.compile(
    r"\b(?:tienes|puedes|necesitas|quieres|sabes|debes|enviame|escribeme|avisame|cuentame|"
    r"revisa tu|ingresa a|escribe a|te (?:envio|escribo|pido|cuento|aviso|informamos|recordamos|confirmamos|recomendamos|pedimos|invitamos|escribimos)|"
    r"tu (?:cuenta|correo|plan|servicio|pago|caso|solicitud|acceso|contraseña|factura|boleta|tarjeta|bicicleta|orden|garantia|hora|cita)|"
    r"contigo|para ti)\b"
)
_RE_USTED_TRATO = re.compile(
    r"\b(?:usted|ustedes|estimado cliente|estimada clienta|estimados clientes|estimadas clientas|"
    r"estimado paciente|estimada paciente|estimados pacientes|estimadas pacientes|"
    r"le (?:informamos|escribimos|enviamos|recordamos|solicitamos|pedimos|confirmamos|agradecemos)|"
    r"les (?:informamos|escribimos|enviamos|recordamos|solicitamos|pedimos|confirmamos|agradecemos)|"
    r"escribanos|contactenos|comuniquese|si necesita|si requiere|revise su|ingrese a|escriba a|"
    r"su (?:cuenta|correo|plan|servicio|pago|caso|solicitud|acceso|contraseña|factura|boleta|tarjeta|bicicleta|orden|garantia|hora|cita))\b"
)
_RE_PAPEL_FISICO = re.compile(
    r"\b(?:papeles?\s+fisicos?|documentos?\s+fisicos?|copias?\s+impresas?|en\s+papel)\b"
)
_RE_NEGACION_PREVIA = re.compile(r"\b(?:no|sin|ni|evitar|evita|en vez de|en lugar de)\s+(?:se\s+)?(?:requiere|requieren|necesita|necesitan|pide|piden|exige|exigen|entrega|entregar|llevar|presentar|usar)?\s*$")


def _sigla_en_iniciales_pauta(sigla, pauta):
    """True si las letras de ``sigla`` coinciden con las iniciales de palabras contiguas en la pauta."""
    palabras = re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]+", pauta)
    sig = plegar(sigla)
    k = len(sig)
    # También permitir saltar preposiciones/artículos breves («Ministerio de Obras Públicas» -> MOP)
    signif = [plegar(w)[0] for w in palabras if plegar(w) not in ("de", "del", "la", "las", "el", "los", "y", "e", "en", "para", "por")]
    for seq in ([plegar(w)[0] for w in palabras], signif):
        for i in range(len(seq) - k + 1):
            if "".join(seq[i : i + k]) == sig:
                return True
    return False
_RE_EMAIL_O_CODIGO = re.compile(r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|\b[A-Z]{1,4}-\d{2,6}\b")


def revisar_cobertura_pauta(texto, pauta):
    """Extrae hechos clave (cifras, horas, correos, códigos) de la pauta y marca los omitidos."""
    pauta_pleg = plegar(pauta)
    pauta_sin_largo = _RE_LARGO_INSTRUCCION.sub(" ", pauta_pleg)
    pleg_t = plegar(texto)
    nums_t = _numeros(texto)
    for h, mm in re.findall(r"\b(\d{1,2})[:.](\d{2})\b", texto):
        nums_t.add(_normalizar_numero(f"{h}.{mm}"))
        nums_t.update({h, mm})

    claves = []
    vistos = set()
    for m in _RE_EMAIL_O_CODIGO.finditer(pauta):
        tok = m.group()
        k = plegar(tok)
        if k not in vistos:
            vistos.add(k)
            claves.append((tok, k in pleg_t))
    # Quitar correos y códigos antes de escanear cifras sueltas para no duplicar sus dígitos
    pauta_nums = re.sub(r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|\b[a-z]{1,4}-\d{2,6}\b", " ", pauta_sin_largo)
    for m in re.finditer(r"\b\d{1,2}:\d{2}\b|\b\d+(?:[.,]\d+)+\b|\b\d{2,}\b", pauta_nums):
        tok = m.group()
        if ":" in tok:
            h, mm = tok.split(":")
            ok = (tok in texto) or (f"{h}.{mm}" in texto) or (f"{h},{mm}" in texto) or (
                h.lstrip("0") and f"{h.lstrip('0')}:{mm}" in texto
            )
            k = f"hora:{h.lstrip('0') or '0'}:{mm}"
        else:
            norm = _normalizar_numero(tok)
            ok = norm in nums_t or tok in texto
            k = f"num:{norm}"
        if k not in vistos:
            vistos.add(k)
            claves.append((tok, ok))

    if not claves:
        return None
    faltantes = [c for c, ok in claves if not ok]
    return {"cubiertos": len(claves) - len(faltantes), "total": len(claves), "faltantes": faltantes}


def revisar_fidelidad(texto, pauta, genero="auto"):
    problemas = []
    pleg_pauta = re.sub(r"\s+", " ", plegar(pauta))
    nums_pauta = _numeros(pauta)
    horas_min = []
    for h, mm in re.findall(r"\b(\d{1,2})[:.](\d{2})\b", pauta):  # «8:30» = «8.30» = «8,30»
        nums_pauta.add(_normalizar_numero(f"{h}.{mm}"))
        nums_pauta.update({h, mm.lstrip("0") or "0", mm})
        hi, mi = int(h), int(mm)
        if 0 <= hi <= 23 and 0 <= mi <= 59:
            horas_min.append(hi * 60 + mi)
    # Diferencias horarias exactas («11:15 a 12:05» → 50 minutos; «02:00 a 05:00» → 3 horas / 180 minutos)
    for i, t1 in enumerate(horas_min):
        for t2 in horas_min[i + 1:]:
            diff = abs(t2 - t1)
            if diff > 0:
                nums_pauta.add(str(diff))
                if diff % 60 == 0:
                    nums_pauta.add(str(diff // 60))
    # Equivalencias de tiempo: «tres semanas» → 21 (días), «48 horas» → 2 (días)
    for m in re.finditer(r"\b(\d+)\s+semanas?\b", pleg_pauta):
        nums_pauta.add(str(int(m.group(1)) * 7))
    for val, _b, _a, b_fin in _numeros_en_palabras(pauta):
        if re.match(r"\s+semanas?\b", plegar(pauta[b_fin : b_fin + 12])):
            nums_pauta.add(str(int(val) * 7))
    enteros = sorted({int(n) for n in nums_pauta if n.isdigit()})
    for pct in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:%|por ciento)", pauta):  # «60 % de 120» → 72
        try:
            f = float(pct.replace(",", "."))
        except ValueError:
            continue
        nums_pauta.update(str(round(e * f / 100)) for e in enteros if len(enteros) <= 40)
    if len(enteros) <= 40:  # sumas y restas de dos cifras de la pauta son aritmética, no invención
        for i, a in enumerate(enteros):
            for b in enteros[i + 1:]:
                nums_pauta.update({str(a + b), str(b - a)})
    # En opinión (Régimen B) se permiten cifras de conocimiento público chileno verificable,
    # salvo que la pauta prohíba explícitamente usar cifras («sin cifras», pero no «sin cifras inventadas»).
    pauta_prohibe_cifras = bool(re.search(
        r"\b(?:sin cifras(?!\s+inventad)|no uses (?:cifras|estadisticas)|no inventes sueldos)\b", pleg_pauta
    ))
    auditar_cifras = (genero not in ("columna", "editorial", "linkedin")) or pauta_prohibe_cifras
    if auditar_cifras:
        for m in re.finditer(r"\d+(?:[.,]\d+)*", texto):
            bruto = m.group()
            norm = _numeros(bruto)
            if not norm:
                continue
            valor = next(iter(norm))
            if valor in nums_pauta or (len(valor) <= 1):
                continue
            problemas.append({
                "tipo": "cifra_no_en_pauta", "cifra": bruto, "linea": _linea_de(texto, m.start()), "fragmento": _fragmento(texto, m.start(), m.end()),
                "penalizacion": 4.0, "consejo": f"La cifra «{bruto}» no está en la pauta. Si no la puedes verificar, bórrala.",
            })
        for valor, bruto, a, b in _numeros_en_palabras(texto):
            if len(valor) <= 1 or valor in nums_pauta:
                continue
            problemas.append({
                "tipo": "cifra_no_en_pauta", "cifra": bruto, "linea": _linea_de(texto, a), "fragmento": _fragmento(texto, a, b),
                "penalizacion": 4.0, "consejo": f"La cifra en palabras «{bruto}» ({valor}) no está en la pauta. Si no la puedes verificar, bórrala.",
            })
    for m in _RE_COMILLAS.finditer(texto):
        cita = m.group(1).strip()
        if len(cita.split()) < 5:
            continue
        if re.sub(r"\s+", " ", plegar(cita)).strip(" .,") not in pleg_pauta:
            problemas.append({
                "tipo": "cita_no_en_pauta", "linea": _linea_de(texto, m.start()), "fragmento": _fragmento(texto, m.start(), m.end(), 0),
                "penalizacion": 6.0,
                "consejo": "Cita textual que no aparece literal en la pauta: cópiala exacta o pásala a estilo indirecto.",
            })
    if genero in _GENEROS_FIDELIDAD_ENTIDADES:
        problemas.extend(_revisar_entidades(texto, pleg_pauta))
        sin_citas_fid = enmascarar_citas(texto)
        pleg_t = plegar(sin_citas_fid)
        for rx, consejo in _PATRONES_INVENCION_SIN_CIFRAS:
            for m in rx.finditer(pleg_t):
                if m.group() not in pleg_pauta:
                    problemas.append({
                        "tipo": "invencion_sin_cifras",
                        "linea": _linea_de(texto, m.start()),
                        "fragmento": _fragmento(texto, m.start(), m.end()),
                        "penalizacion": 4.0,
                        "consejo": consejo,
                    })
        # Siglas aisladas entre paréntesis tipo (MIM) ausentes de la pauta
        siglas_vistas = set()
        for m in _RE_SIGLA_PAREN.finditer(sin_citas_fid):
            sig = m.group(1)
            if sig in siglas_vistas or sig in _SIGLAS_COMUNES_CL:
                continue
            if re.search(rf"\b{re.escape(sig)}\b", pauta) or _sigla_en_iniciales_pauta(sig, pauta):
                continue
            siglas_vistas.add(sig)
            problemas.append({
                "tipo": "sigla_no_en_pauta",
                "categoria": "fidelidad",
                "sigla": sig,
                "linea": _linea_de(texto, m.start()),
                "fragmento": _fragmento(texto, m.start(), m.end()),
                "penalizacion": 3.5,
                "consejo": f"La sigla «({sig})» no figura en la pauta. Si la inventaste o no es verificable, bórrala.",
            })
        # Distorsión de formato: la pauta especifica PDF y el borrador lo cambia por papeles físicos
        if re.search(r"\bpdf\b", pleg_pauta) and not _RE_PAPEL_FISICO.search(pleg_pauta):
            for m in _RE_PAPEL_FISICO.finditer(pleg_t):
                previo = pleg_t[max(0, m.start() - 40) : m.start()]
                if _RE_NEGACION_PREVIA.search(previo):
                    continue
                problemas.append({
                    "tipo": "distorsion_hecho",
                    "categoria": "fidelidad",
                    "linea": _linea_de(texto, m.start()),
                    "fragmento": _fragmento(texto, m.start(), m.end()),
                    "penalizacion": 4.0,
                    "consejo": "La pauta indica formato PDF, no papeles físicos. Mantén el formato exacto de la pauta.",
                })
    return problemas


# ---------------------------------------------------------------------------
# Revisión específica de escenarios v6 (`paper` y `x`)
# ---------------------------------------------------------------------------

_RE_CITA_PAREN_SEG = re.compile(
    r"^(?:(?:vease|ver|cfr\.?|cf\.?|p\.?\s*ej\.?,?|ej\.?,?|por ejemplo,?|en|segun|citado en|cit\.\s*en)\s+)*"
    r"(?P<autor>[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñü'.-]+(?:\s+(?:de|del|la|las|los|van|von|y|&|e|et\s+al\.?|[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñü'.-]+)){0,5})"
    r"\s*,\s*(?P<anos>(?:19\d{2}|20\d{2})[a-d]?(?:\s*,\s*(?:19\d{2}|20\d{2})[a-d]?)*)"
)
_RE_CITA_NARRATIVA = re.compile(
    r"\b(?P<autor>(?:(?:De\s+la|De|Del|Van|Von)\s+)?[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñü'-]{1,}"
    r"(?:\s+(?:y|&|e)\s+(?:(?:De\s+la|De|Del|Van|Von)\s+)?[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñü'-]{1,}|\s+et\s+al\.?)?)"
    r"\s*\((?P<anos>(?:19\d{2}|20\d{2})[a-d]?(?:\s*,\s*(?:19\d{2}|20\d{2})[a-d]?)*)"
    r"(?:\s*[,:]\s*(?:pp?\.\s*\d+(?:[-–]\d+)?|\d+))?\)"
)
_RE_PREFIJO_CITA = re.compile(r"^(?:(?:véase|vease|ver|cfr\.?|cf\.?|p\.?\s*ej\.?,?|ej\.?,?|por ejemplo,?|en|según|segun|citado en|cit\.\s*en)\s+)+", re.I)


def _autores_clave(autor_bruto):
    """Extrae apellidos/siglas plegados significativos de un bloque de autoría."""
    limpio = re.sub(r"\bet\s+al\.?", "", autor_bruto, flags=re.I)
    partes = re.findall(r"[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñü'-]{1,}", limpio)
    claves = []
    for p in partes:
        pl = plegar(p).strip(".'")
        if not pl or pl in ("de", "del", "la", "las", "los", "van", "von", "et", "al"):
            continue
        claves.append(pl)
    return claves


def _extraer_dois(texto):
    """Extrae DOIs normalizados del texto: lista de (doi_norm, bruto, ini, fin)."""
    salida = []
    for m in _RE_DOI.finditer(texto):
        bruto = m.group().rstrip(".,;)]}")
        salida.append((bruto.lower(), bruto, m.start(), m.start() + len(bruto)))
    return salida


def _extraer_citas_autor_ano(texto):
    """Extrae citas autor-año (parentéticas y narrativas) de un texto académico."""
    citas = []
    rangos_paren = []
    for m in re.finditer(r"\(([^()\n]{5,240})\)", texto):
        rangos_paren.append((m.start(), m.end()))
        interior = m.group(1)
        for seg in interior.split(";"):
            seg_limpio = _RE_PREFIJO_CITA.sub("", seg.strip())
            mc = _RE_CITA_PAREN_SEG.match(seg_limpio)
            if not mc:
                continue
            autor_bruto = mc.group("autor").strip()
            claves = _autores_clave(autor_bruto)
            if not claves or claves[0] in _NO_AUTOR_CITA:
                continue
            for ano in re.findall(r"(?:19|20)\d{2}", mc.group("anos")):
                citas.append((f"{claves[0]}:{ano}", f"({autor_bruto}, {ano})", claves, ano, m.start(), m.end()))

    for m in _RE_CITA_NARRATIVA.finditer(texto):
        if any(a <= m.start() < b for a, b in rangos_paren):
            continue
        autor_bruto = m.group("autor").strip()
        claves = _autores_clave(autor_bruto)
        if not claves or claves[0] in _NO_AUTOR_CITA:
            continue
        for ano in re.findall(r"(?:19|20)\d{2}", m.group("anos")):
            citas.append((f"{claves[0]}:{ano}", f"{autor_bruto} ({ano})", claves, ano, m.start(), m.end()))
    return citas


def _cita_respaldada_en_pauta(claves, ano, citas_pauta_set, pleg_pauta):
    if all((c, ano) in citas_pauta_set for c in claves):
        return True
    for m_ano in re.finditer(r"\b" + re.escape(ano) + r"\b", pleg_pauta):
        ventana = pleg_pauta[max(0, m_ano.start() - 140) : min(len(pleg_pauta), m_ano.end() + 140)]
        if all(re.search(r"\b" + re.escape(c).replace(r"\-", r"[-\s]") + r"\b", ventana) for c in claves):
            return True
    return False


def _revisar_citas_paper(texto, pauta):
    """Audita citas autor-año y DOIs en ``genero == 'paper'`` contra la pauta."""
    problemas = []
    bloqueantes = []
    pleg_pauta = re.sub(r"\s+", " ", plegar(pauta))
    citas_pauta_set = {(c, ano) for _, _, claves, ano, _, _ in _extraer_citas_autor_ano(pauta) for c in claves}
    dois_pauta = {d for d, _, _, _ in _extraer_dois(pauta)}

    dois_inv = []
    dois_vistos = set()
    for doi_norm, bruto, ini, fin in _extraer_dois(texto):
        if doi_norm in dois_pauta or doi_norm in dois_vistos:
            continue
        dois_vistos.add(doi_norm)
        dois_inv.append((bruto, ini, fin))
        problemas.append({
            "tipo": "cita_inventada",
            "subtipo": "doi",
            "categoria": "fidelidad",
            "cita": bruto,
            "linea": _linea_de(texto, ini),
            "fragmento": _fragmento(texto, ini, fin),
            "penalizacion": 10.0,
            "consejo": f"DOI inexistente en la pauta («{bruto}»). Prohibido inventar DOIs o referencias bibliográficas.",
        })
    if dois_inv:
        b0, i0, f0 = dois_inv[0]
        bloqueantes.append(_bloqueante(
            "cita_inventada",
            f"DOI no presente en la pauta: «{b0}». En papers está prohibido inventar DOIs.",
            texto, i0, f0,
        ))

    citas_inv = []
    citas_vistas = set()
    for clave, etiqueta, claves, ano, ini, fin in _extraer_citas_autor_ano(texto):
        if clave in citas_vistas:
            continue
        if _cita_respaldada_en_pauta(claves, ano, citas_pauta_set, pleg_pauta):
            continue
        citas_vistas.add(clave)
        citas_inv.append((etiqueta, ini, fin))
        problemas.append({
            "tipo": "cita_inventada",
            "subtipo": "autor_ano",
            "categoria": "fidelidad",
            "cita": etiqueta,
            "linea": _linea_de(texto, ini),
            "fragmento": _fragmento(texto, ini, fin),
            "penalizacion": 6.0,
            "consejo": f"Cita «{etiqueta}» no aparece en la pauta. Cita solo referencias entregadas o verificables en la pauta.",
        })
    if len(citas_inv) >= 2:
        etiquetas = ", ".join(e for e, _, _ in citas_inv[:4])
        bloqueantes.append(_bloqueante(
            "cita_inventada",
            f"{len(citas_inv)} citas autor-año ausentes de la pauta ({etiquetas}). Elimina toda referencia inventada.",
            texto, citas_inv[0][1], citas_inv[0][2],
        ))
    return problemas, bloqueantes


_RE_HILO_NUM = re.compile(
    r"(?:^|\n)(?=\s*(?:\[?\d{1,2}\s*/\s*\d{0,2}\]?|\d{1,2}[.)]|(?:post|tuit)\s+\d{1,2}\s*:)\s+\S)",
    re.I,
)
_RE_PAUTA_POST_UNICO = re.compile(
    r"\b(?:post unico|un solo post|un solo tuit|tuit unico|respuesta|quote[- ]?tweet)\b"
)


def dividir_posts_x(texto, pauta=None, max_chars_post=280):
    """Divide un borrador de X en posts individuales con sus spans: [(idx, texto_post, ini, fin), ...]."""
    bruto = texto.strip()
    if not bruto:
        return []
    offset_base = texto.find(bruto)

    def _construir_spans(partes, cursor_ini=offset_base):
        res = []
        cursor = cursor_ini
        for p in partes:
            limpio = p.strip()
            if not limpio:
                continue
            pos = texto.find(limpio, cursor)
            if pos < 0:
                pos = max(0, cursor)
            res.append((len(res) + 1, limpio, pos, pos + len(limpio)))
            cursor = pos + len(limpio)
        return res

    # 1) Separador explícito ---
    if re.search(r"^\s*-{3,}\s*$", bruto, re.M):
        partes = re.split(r"\n\s*-{3,}\s*\n|^\s*-{3,}\s*\n|\n\s*-{3,}\s*$", bruto, flags=re.M)
        return _construir_spans(partes)

    # 2) Bloques numerados de hilo (1/, 1/5, 1., 1), Post 1:, Tuit 1:)
    inicios_num = [m.start() + (1 if m.group().startswith("\n") else 0) for m in _RE_HILO_NUM.finditer(bruto)]
    if len(inicios_num) >= 2:
        partes = []
        if inicios_num[0] > 0 and bruto[: inicios_num[0]].strip():
            partes.append(bruto[: inicios_num[0]])
        for k, ini in enumerate(inicios_num):
            fin = inicios_num[k + 1] if k + 1 < len(inicios_num) else len(bruto)
            partes.append(bruto[ini:fin])
        return _construir_spans(partes)

    # 3) Múltiples bloques de párrafo en hilo (>=3 bloques) si la pauta no pide post único/respuesta
    parrafos = re.split(r"\n\s*\n", bruto)
    pide_unico = bool(pauta and _RE_PAUTA_POST_UNICO.search(plegar(pauta)))
    if len(parrafos) >= 3 and not pide_unico:
        return _construir_spans(parrafos)

    return [(1, bruto, offset_base, offset_base + len(bruto))]


def _revisar_escenario_x(normal, pauta=None, max_chars_post=280):
    """Reglas específicas de X: límite estricto <= max_chars_post, hashtags/emojis de slop y redundancia de hilo."""
    problemas = []
    bloqueantes = []
    posts = dividir_posts_x(normal, pauta=pauta, max_chars_post=max_chars_post)
    meta = []
    for idx, ptxt, ini, fin in posts:
        n_chars = len(ptxt)
        excede = n_chars > max_chars_post
        meta.append({"indice": idx, "chars": n_chars, "excede": excede})
        if excede:
            bloq = _bloqueante(
                "x_excede_280",
                f"Post {idx} tiene {n_chars} caracteres (máximo {max_chars_post}; sobran {n_chars - max_chars_post}). Acórtalo.",
                normal, ini, fin,
            )
            bloq["post"] = idx
            bloq["chars"] = n_chars
            bloq["max_chars"] = max_chars_post
            bloqueantes.append(bloq)

    # Emojis icónicos de thread-slop (🧵, 👇) -> además de `emoji`, marcar `x_slop`
    for em in ("🧵", "👇"):
        pos = normal.find(em)
        if pos >= 0:
            problemas.append({
                "tipo": "x_slop",
                "categoria": "metadiscurso",
                "linea": _linea_de(normal, pos),
                "fragmento": _fragmento(normal, pos, pos + len(em)),
                "penalizacion": 5.0,
                "consejo": f"Emoji de plantilla de hilo en X («{em}»). Quítalo y entra directo con la tesis o el dato.",
            })

    # Exceso de hashtags (>=2)
    hashtags = _RE_HASHTAG.findall(normal)
    if len(hashtags) >= 2:
        pos_h = normal.find(hashtags[0])
        problemas.append({
            "tipo": "x_slop",
            "categoria": "metadiscurso",
            "linea": _linea_de(normal, max(0, pos_h)),
            "fragmento": f"{len(hashtags)} hashtags ({', '.join(hashtags[:4])})",
            "penalizacion": 4.0,
            "consejo": "Exceso de hashtags en X (≥2). Quítalos para que lea como un post real y no como folleto.",
        })

    # Redundancia entre posts de un hilo (>=3 posts)
    if len(posts) >= 3:
        _stop_x = frozenset(
            "para como pero sobre entre desde hasta donde cuando mientras segun ademas tambien solo "
            "esta este estos estas ese esa esos esas sera seran fueron tiene tienen haber habia "
            "hacer porque todo toda todos todas mas menos muy aqui alla hilo post tuit".split()
        )
        sets_post = []
        for idx, ptxt, ini, fin in posts:
            toks_p = {w for w in re.findall(r"[a-zñ]{4,}", plegar(ptxt)) if w not in _stop_x}
            sets_post.append((idx, toks_p, ini, fin))
        pares = []
        for i in range(len(sets_post)):
            if len(sets_post[i][1]) < 6:
                continue
            for j in range(i + 1, len(sets_post)):
                if len(sets_post[j][1]) < 6:
                    continue
                u = sets_post[i][1] | sets_post[j][1]
                if u:
                    jac = len(sets_post[i][1] & sets_post[j][1]) / len(u)
                    pares.append((jac, sets_post[i][0], sets_post[j][0], sets_post[j][2], sets_post[j][3]))
        pares.sort(reverse=True)
        if pares:
            max_jac, i1, i2, ini2, fin2 = pares[0]
            top2 = (pares[0][0] + pares[1][0]) / 2.0 if len(pares) >= 2 else max_jac
            if max_jac >= 0.40 or (len(pares) >= 2 and top2 >= 0.33):
                problemas.append({
                    "tipo": "x_hilo_redundante",
                    "categoria": "estructura",
                    "linea": _linea_de(normal, ini2),
                    "fragmento": f"Posts {i1} y {i2} repiten el mismo contenido (solapamiento {max_jac:.2f})",
                    "penalizacion": 4.0,
                    "consejo": f"Los posts {i1} y {i2} dicen casi lo mismo. Cada post del hilo debe aportar un dato o paso nuevo.",
                })
    return problemas, bloqueantes, meta


# ---------------------------------------------------------------------------
# Revisión completa
# ---------------------------------------------------------------------------


def enmascarar_citas(texto):
    """Reemplaza el interior de las citas entre comillas por espacios (mismo largo)."""
    return _RE_COMILLAS.sub(lambda m: m.group(0)[0] + " " * (len(m.group(0)) - 2) + m.group(0)[-1], texto)


def _bloqueante(tipo, consejo, texto=None, ini=None, fin=None, linea=None):
    d = {"tipo": tipo, "consejo": consejo, "penalizacion": 10.0}
    if texto is not None and ini is not None:
        d["linea"] = _linea_de(texto, ini)
        d["fragmento"] = _fragmento(texto, ini, fin if fin is not None else ini + 1)
    elif linea is not None:
        d["linea"] = linea
    return d


def _es_linea_firma(linea):
    s = linea.strip()
    if not s:
        return True
    if s[-1] in ".!?":
        return False
    pals = s.split()
    if len(pals) <= 6:
        return True
    if len(pals) <= 12 and s[0].isupper():
        caps = sum(1 for w in pals if w[0].isupper())
        if caps >= 3 and (caps / len(pals)) >= 0.45:
            return True
    return False


def parrafos_firma(texto):
    """Si el texto termina en un bloque de despedida/firma (líneas cortas o firma institucional), devuelve lo anterior a él."""
    lineas = texto.rstrip().split("\n")
    i = len(lineas)
    while i > 0 and _es_linea_firma(lineas[i - 1]):
        i -= 1
        if len(lineas) - i > 5:
            return None
    if i == len(lineas) or i == 0:
        return None
    return "\n".join(lineas[:i]).rstrip()


def _detectar_bucle(tokens):
    """Bucle de generación: 8-grama repetido 3+ veces o 15-grama repetido 2+ veces."""
    v8 = Counter(tuple(tokens[i : i + 8]) for i in range(max(0, len(tokens) - 7)))
    v15 = Counter(tuple(tokens[i : i + 15]) for i in range(max(0, len(tokens) - 14)))
    return [" ".join(k) for k, v in v8.items() if v >= 3] + [" ".join(k) for k, v in v15.items() if v >= 2]


def _literal_evidencia(texto):
    return " ".join(unicodedata.normalize("NFC", texto).casefold().split())


def _contiene_literal(texto, frase):
    # Un límite de palabra por sí solo deja pasar 105 en 1.105, 105,8 y 105:30.
    inicio = r"(?<!\w)" if frase[0].isalnum() else ""
    fin = r"(?!\w)" if frase[-1].isalnum() else ""
    if frase[0].isdigit():
        inicio += r"(?<!\d[.,:])(?<![−+-])"
    if frase[-1].isdigit():
        fin += r"(?![.,:]\d)"
    return re.search(inicio + re.escape(frase) + fin, texto) is not None


def _contrastar_evidencia(evidencia, piezas):
    """Comprueba el contrato de frases de cada hecho en cada capa indicada."""
    if evidencia is None:
        return []
    if not isinstance(evidencia, dict) or set(evidencia) != {"hechos"}:
        raise ValueError("La evidencia debe ser un objeto con la clave hechos.")
    hechos = evidencia["hechos"]
    if not isinstance(hechos, list) or not hechos:
        raise ValueError("evidencia.hechos debe ser una lista no vacía.")
    textos = {capa: _literal_evidencia(texto) for capa, texto in piezas.items()}
    ids = set()
    alertas = []
    for i, hecho in enumerate(hechos):
        ruta = f"evidencia.hechos[{i}]"
        if not isinstance(hecho, dict) or set(hecho) - {"id", "fuente", "capas", "exigir", "evitar"}:
            raise ValueError(f"{ruta} debe ser un objeto con campos conocidos.")
        for campo in ("id", "fuente"):
            if not isinstance(hecho.get(campo), str) or not hecho[campo].strip():
                raise ValueError(f"{ruta}.{campo} debe ser texto no vacío.")
        clave = _literal_evidencia(hecho["id"])
        if clave in ids:
            raise ValueError(f"{ruta}.id repetido.")
        ids.add(clave)
        capas = hecho.get("capas", ["cuerpo"])
        if (not isinstance(capas, list) or not capas
                or any(c not in ("cuerpo", "titulo", "bajada", "grafico", "resumen") for c in capas)
                or len(set(capas)) != len(capas)):
            raise ValueError(f"{ruta}.capas debe enumerar capas válidas sin repeticiones.")
        reglas = {}
        for campo in ("exigir", "evitar"):
            frases = hecho.get(campo, [])
            if not isinstance(frases, list) or any(not isinstance(f, str) or not f.strip() for f in frases):
                raise ValueError(f"{ruta}.{campo} debe ser una lista de frases no vacías.")
            reglas[campo] = {_literal_evidencia(f): f for f in frases}
        if not any(reglas.values()):
            raise ValueError(f"{ruta} requiere al menos una frase en exigir o evitar.")
        if reglas["exigir"].keys() & reglas["evitar"].keys():
            raise ValueError(f"{ruta} exige y prohíbe la misma frase.")
        for capa in capas:
            base = {"categoria": "fidelidad", "hecho": hecho["id"], "fuente": hecho["fuente"], "capa": capa}
            if not textos.get(capa):
                alertas.append({**base, "tipo": "evidencia_omitida", "fragmento": capa,
                                "consejo": f"Falta la capa {capa} para contrastar el hecho."})
                continue
            for campo, frases in reglas.items():
                for literal, frase in frases.items():
                    exigida = campo == "exigir"
                    if _contiene_literal(textos[capa], literal) != exigida:
                        alertas.append({
                            **base, "tipo": "evidencia_omitida" if exigida else "evidencia_contradicha",
                            "fragmento": frase,
                            "consejo": ("Falta la frase requerida. Comprueba el hecho en la fuente." if exigida
                                        else "El texto contiene una frase que la evidencia pide evitar."),
                        })
    return alertas


# Señales de revisión, no equivalencias semánticas. Se comparan afirmaciones
# cercanas y se conserva la fuente para resolver la duda fuera del puntaje.
_OPUESTOS = [
    ("sentido", "subio|aumento|crecio|alza|mas", "bajo|disminuyo|cayo|caida|menos"),
    ("sentido", r"aprobo|aprobado|acepto|admitio", r"rechazo|rechazado|denego"),
    ("fecha", "antes|anterior|anticipadamente", "despues|posterior|ya sabiamos"),
    ("estado", r"proyect\w*|estima\w*|plane\w*|preve\w*|meta|propone|propuest\w*|promet\w*|pendiente|"
               r"previst\w*|recomend\w*|simul\w*|admisible|reservo|preferencia|probando|ensaya|se abrio",
     r"ejecuto|ejecutad\w*|entrego|inaugur\w*|termin\w*|construyo|completo|realizo|aprobo|vigente|instalo|"
     r"aprobad\w*|adjudic\w*|registrad\w*|definitiv\w*|recibio|ya"),
    ("estado", "habria|podria|seria|tendria|deberia|podrian|habrian", "fue|es|tiene|tuvo|hubo|ocurrio"),
    ("ausencia", r"sin datos?|sin registro|no consta|no figura|no aparece|no se sabe|falta|omiten|imposible saber",
     r"nunca|jamas|ningun\w*|cero|no ocurrio|permite descartar"),
    ("alcance", r"muestra|inspeccionad\w*|entre quienes|validos|encuestad\w*|consultad\w*|respondieron|solo|unico|algun\w*",
     r"todos|todas|totalidad|poblacion|muchos|siempre"),
    ("causa", r"coincid\w*|asocia\w*|correlacion", "causo|provoco|produjo|explica|genero|debido"),
    ("negacion", r"incluy\w*|incluid\w*|confirm\w*", r"excluy\w*|descart\w*|salvo|excepto"),
    ("negacion", r"mantuvo|mantiene|sigue|exige", r"dejo de|elimino|suprimio"),
]
_PARES = [(k, re.compile(r"\b(?:" + a + r")\b"), re.compile(r"\b(?:" + b + r")\b"))
          for k, a, b in _OPUESTOS]
_NEGACION_DATOS = re.compile(r"\b(?:no|tampoco|nunca|jamas|sin|ningun[ao]?|al margen|falta|omiten|imposible)\b")
_FECHA_DATOS = re.compile(
    r"\b(?:(?:\d{1,2} de )?(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)"
    r"(?: de \d{4})?|lunes|martes|miercoles|jueves|viernes|sabado|domingo|\d{1,2}:\d{2}|(?:19|20)\d{2})\b")
_ROLES_FECHA = [
    r"comenz\w*|empez\w*|abrio|inici\w*|desde|comienza",
    r"termin\w*|cerro|fin|finaliz\w*|hasta|vence",
    r"anunci\w*|public\w*|difund\w*",
    r"cambio|rige|regir\w*|vigencia|vigente",
    r"levant\w*|recogi\w*|capt\w*|tomo|toma",
    r"disponible|consult\w*|acced\w*",
    r"reabr\w*|volvio",
]
_ROLES_FECHA = [re.compile(r"\b(?:" + x + r")\b") for x in _ROLES_FECHA]
_MEDIDA_DATOS = re.compile(
    r"(?<![\d:.,])(\d+(?:[.,]\d+)*)\s*(?:(?:por cada |el |la ))?"
    r"(%|[a-zñ]+(?:\s+(?:por (?:hora|segundo|minuto|dia)|cuadrados|lineales|cubicos|anuales|mensuales|al año|al mes))?)")
_ACTOR_DATOS = re.compile(
    r"\b(?:junta|direccion|universidad|municipalidad|municipio|sindicato|naviera|club|liceo|alcalde\w*|"
    r"director\w*|consultora|asociacion|trabajadores|escolares|cooperativa|mercado|archivo|familia|"
    r"editor\w*|niet[ao]|empresa|organizacion|concejo|consejo|comision|ministerio|gobierno|fiscalia|"
    r"tribunal|instituto|fundacion|servicio|banco|hospital|contraloria|seremi|policia)\b")


def _anclas_datos(frase):
    return {w[:6] if w.isalpha() else w for w in re.findall(r"\d+(?:[.,:]\d+)*|[a-zñ]{4,}", frase)
            if w not in {"para", "desde", "esta", "este", "segun", "como", "entre", "durante", "sobre", "hasta"}}


def _cambio_fecha(a, b):
    fechas, nuevas = set(_FECHA_DATOS.findall(a)), set(_FECHA_DATOS.findall(b))
    if not fechas or not nuevas:
        return False
    if fechas.isdisjoint(nuevas):
        return True
    # Si el resumen retiene solo una fecha, contrastar el hito al que se refiere.
    if len(fechas) > 1 and len(nuevas) == 1:
        for parte in re.split(r"\s+y\s+|[;]", a):
            locales = set(_FECHA_DATOS.findall(parte))
            if locales and locales.isdisjoint(nuevas) and any(rx.search(parte) and rx.search(b) for rx in _ROLES_FECHA):
                return True
    return False


def _medidas(frase):
    ignorar = {"y", "o", "a", "en", "de", "del", "que", "por", "para", "con", "al", "no", "se", "son", "eran"}
    for n, u in _MEDIDA_DATOS.findall(frase):
        if u not in ignorar and not _FECHA_DATOS.fullmatch(n):
            yield n, u.replace(" al año", " anuales").replace(" al mes", " mensuales")


def _cambio_local(a, b, edicion=False):
    """Compara oraciones alineadas. Una ampliación puede agregar una salvedad."""
    for tipo, x, y in _PARES:
        dx = len(x.findall(a)) - len(x.findall(b))
        dy = len(y.findall(a)) - len(y.findall(b))
        if dx * dy < 0:
            return tipo
    if re.search(r"\b(?:entre quienes|entre los que|de quienes)\b", a) and re.search(r"\b(?:todos|todas)\b", b):
        return "alcance"
    if _cambio_fecha(a, b):
        return "fecha"
    if bool(_NEGACION_DATOS.search(a)) != bool(_NEGACION_DATOS.search(b)):
        # «Sin» puede ser un complemento agregado después de la proposición.
        if _NEGACION_DATOS.search(a) or edicion or re.search(r"\b(?:incluso sin|no \w+)\b", b) and (
                re.sub(r"\bno ", "", b) == a or "solo si" in a):
            return "negacion"
    na, nb = (re.findall(r"\b\d+(?:[.,:]\d+)*\b", f) for f in (a, b))
    if edicion:
        def orden(frase):
            cantidades = [(m.start(), m.group()) for m in re.finditer(r"\b\d+(?:[.,:]\d+)*\b", frase)]
            cantidades.extend((ini, n) for n, _, ini, _ in _numeros_en_palabras(frase))
            return [n for _, n in sorted(cantidades)]
        na, nb = orden(a), orden(b)
    if na != nb and (sorted(na) == sorted(nb) or edicion and len(na) == len(nb)):
        return "orden_cifras"
    medidas = {}
    for n, u in _medidas(a):
        medidas.setdefault(n, set()).add(u)
    for n, u in _medidas(b):
        if n in medidas and u not in medidas[n] and not any(
                x.startswith(u + " ") or u.startswith(x + " ") for x in medidas[n]):
            return "unidad"
    return None


def _contrastar_oraciones(texto, referencia, capa):
    fuentes = dividir_oraciones(referencia)
    originales = [plegar(s) for s in fuentes]
    oraciones = dividir_oraciones(texto)
    destino = [plegar(s) for s in oraciones]
    # Al editar una copia casi idéntica, la posición da contexto incluso si
    # se reemplazó una oración completa o se intercambiaron dos cantidades.
    edicion = (len(destino) == len(fuentes) >= 4 and
               sum(a == b for a, b in zip(originales, destino)) >= len(destino) * 0.7)
    literales = set(originales)
    indice, claves, actores = {}, [], []
    for i, a in enumerate(originales):
        actores.append(set(_ACTOR_DATOS.findall(a)))
        claves.append(_anclas_datos(a))
        if a.startswith(("¿", "escribe ", "distingue ")) or "incluye literalmente" in a:
            continue
        for palabra in claves[i]:
            indice.setdefault(palabra, []).append(i)
    for j, f in enumerate(destino):
        if f in literales:
            continue
        tokens = _anclas_datos(f)
        candidatos = Counter(i for w in tokens for i in indice.get(w, ()))
        if edicion:
            i = j
        else:
            # Dice con al menos dos anclas. Más exigente si hay muchas fuentes.
            valor, indice_neg = max(((2 * n / (len(tokens) + len(claves[i])), -i)
                                     for i, n in candidatos.items() if n >= 2), default=(0, 0))
            # Una atribución puede atraer la coincidencia hacia el emisor
            # equivocado. Contrastar el objeto y la cifra independientemente.
            presentes = set(_ACTOR_DATOS.findall(f))
            if presentes and len(fuentes) <= 4 and any(presentes & grupo for grupo in actores):
                foco = [(sum(2 if w.isdigit() else 1 for w in tokens & claves[k]
                             if len(indice.get(w, ())) == 1 and w not in {x[:6] for x in presentes}), k)
                        for k in candidatos if actores[k] and not actores[k] & presentes]
                if foco and max(foco)[0] >= 2:
                    valor, indice_neg = 1, -max(foco)[1]
            if valor < (0.40 if len(fuentes) <= 4 else 0.65):
                continue
            i = -indice_neg
        tipo = _cambio_local(originales[i], f, edicion)
        if not tipo:
            # Dos actores distintos, uno de otra afirmación de la fuente.
            presentes = set(_ACTOR_DATOS.findall(f))
            if actores[i] and presentes and actores[i].isdisjoint(presentes) and any(
                    otros & presentes for otros in actores):
                tipo = "atribucion"
        if tipo:
            original = fuentes[i]
            yield {"tipo": "posible_cambio_" + tipo, "categoria": "fidelidad", "capa": capa,
                   "fragmento": oraciones[j][:240], "fuente": original[:240],
                   "consejo": f"Revisa {tipo.replace('_', ' ')} en {capa} frente a «{original[:180]}»."}


def revisar(texto, genero="auto", min_palabras=None, max_palabras=None, pauta=None, permitir_markdown=False,
            formato=None, umbral=None, max_chars_post=None, evidencia=None, capas=None,
            min_resumen=None, max_resumen=None):
    """Revisa ``texto`` y devuelve un dict con nota, veredicto y problemas."""
    datos = genero == "reportaje_datos"
    if capas is None:
        capas = {}
    if not isinstance(capas, dict) or any(
        k not in ("titulo", "bajada", "grafico", "resumen") or not isinstance(v, str)
        for k, v in capas.items()
    ):
        raise ValueError("capas admite titulo, bajada, grafico y resumen como texto")
    if pauta is not None and not pauta.strip():
        pauta = None
    if datos and min_palabras is not None and max_palabras is not None and min_palabras > max_palabras:
        raise ValueError("El mínimo supera al máximo")
    original = texto
    bloqueantes = []
    palabras_capas = {k: contar_palabras(unicodedata.normalize("NFC", valor)) for k, valor in capas.items()}
    cumple_resumen = None
    if min_resumen is not None or max_resumen is not None:
        if not datos:
            raise ValueError("Los límites del resumen requieren el género reportaje_datos.")
        if any(x is not None and (type(x) is not int or x < 1) for x in (min_resumen, max_resumen)):
            raise ValueError("Los límites del resumen deben ser enteros positivos.")
        if min_resumen is not None and max_resumen is not None and min_resumen > max_resumen:
            raise ValueError("El mínimo del resumen supera al máximo.")
        n = palabras_capas.get("resumen", 0)
        cumple_resumen = bool(n) and (min_resumen is None or n >= min_resumen) and (
            max_resumen is None or n <= max_resumen)
        if not cumple_resumen:
            if not n:
                consejo = "Falta el resumen solicitado en las capas."
            elif min_resumen and n < min_resumen:
                consejo = f"El resumen tiene {n} palabras. El mínimo es {min_resumen}. Aclara el alcance o la fuente."
            else:
                consejo = (f"El resumen tiene {n} palabras. El máximo es {max_resumen}. "
                           "Recorta contexto secundario y conserva el límite que cambia la conclusión.")
            bloqueantes.append(dict(_bloqueante("largo_resumen", consejo), capa="resumen", penalizacion=0.0))
    if datos and not texto.strip():
        bloqueantes.append(_bloqueante("cuerpo_vacio", "Falta el cuerpo del reportaje."))
    if genero == "x" and max_chars_post is None:
        max_chars_post = 280

    json_cadenas = None
    if formato == "json":
        bruto = texto.strip()
        if bruto.startswith("```"):
            bloqueantes.append(_bloqueante("json_en_bloque_de_codigo", "Entrega solo el objeto JSON, sin ``` alrededor."))
            bruto = re.sub(r"^```[a-z]*\s*|\s*```$", "", bruto)
        try:
            obj = json.loads(bruto)
            cadenas = []

            def _juntar(o):
                if isinstance(o, str):
                    cadenas.append(o)
                elif isinstance(o, dict):
                    for v in o.values():
                        _juntar(v)
                elif isinstance(o, list):
                    for v in o:
                        _juntar(v)

            _juntar(obj)
            json_cadenas = list(cadenas)
            if isinstance(obj, dict) and isinstance(obj.get("texto"), str) and isinstance(obj.get("n_palabras"), int):
                real = contar_palabras(obj["texto"])
                if obj["n_palabras"] != real:
                    bloqueantes.append(_bloqueante(
                        "json_conteo_inexacto",
                        f"El campo n_palabras dice {obj['n_palabras']}, pero «texto» tiene exactamente {real} palabras. Corrígelo.",
                    ))
            texto = "\n\n".join(c for c in cadenas if len(c.split()) >= 3) or bruto
        except ValueError as e:
            bloqueantes.append(_bloqueante("json_invalido", f"El JSON no parsea ({e}). Entrega un objeto válido y nada más."))

    normal = unicodedata.normalize("NFC", texto)
    pleg = plegar(normal)
    n_palabras = contar_palabras(normal)
    tokens = tokenizar(normal)

    # --- Bloqueantes -------------------------------------------------------
    invisibles = [(i, c) for i, c in enumerate(original) if (unicodedata.category(c) in ("Cf", "Co") or
                  (unicodedata.category(c) == "Zs" and c != " ") or (unicodedata.category(c) == "Cc" and c not in "\n\r\t"))]
    if invisibles:
        i, c = invisibles[0]
        bloqueantes.append(_bloqueante("unicode_invisible",
                                       f"{len(invisibles)} carácter(es) invisible(s) o espacio raro (U+{ord(c):04X}). Bórralos.",
                                       original, i, i + 1))
    if not permitir_markdown and formato != "json" and genero != "paper":
        for rx, tipo, consejo in (
            (_RE_TITULO_MD, "titulo_markdown", "Título con # no pedido: bórralo."),
            (_RE_NEGRITA, "negrita", "Negritas no pedidas: quítalas."),
            (_RE_VINETA, "vinetas", "Viñetas o lista numerada no pedidas: pásalas a prosa."),
            (_RE_SEPARADOR, "separador", "Separador (***, ---) no pedido: bórralo."),
        ):
            if genero == "x" and tipo == "separador":
                continue
            if genero == "x" and tipo == "vinetas":
                # En hilos de X, numeración tipo "1. ..." / "2. ..." delimita posts; solo bloquear viñetas no numeradas
                m = re.search(r"^\s*[-*•▪◦]\s+\S", normal, re.MULTILINE)
            else:
                m = rx.search(normal)
            if m:
                bloqueantes.append(_bloqueante(tipo, consejo, normal, m.start(), m.end()))
    m = _RE_EMOJI.search(normal)
    if m:
        bloqueantes.append(_bloqueante("emoji", "Emojis: bórralos.", normal, m.start(), m.end()))
    m = _RE_VOZ_ASISTENTE.search(pleg)
    if m:
        bloqueantes.append(_bloqueante("voz_de_asistente",
                                       "Voz de asistente («Aquí tienes», «Espero que te sirva», notas o conteos). Entrega solo el texto.",
                                       normal, m.start(), m.end()))
    m = _RE_FIRMA.search(normal)
    if m and genero not in ("correo", "comunicado"):
        bloqueantes.append(_bloqueante("firma_o_relleno_web", "Firma, byline o «Lee también» no pedidos: bórralos.",
                                       normal, m.start(), m.end()))
    m = (_RE_OTRO_ALFABETO_PAPER if genero == "paper" else _RE_OTRO_ALFABETO).search(normal)
    if m:
        bloqueantes.append(_bloqueante("otro_alfabeto", "Caracteres de otro alfabeto (chino, cirílico…): fuga de idioma. Bórralos.",
                                       normal, m.start(), m.end()))
    ingles = []
    sin_citas = enmascarar_citas(normal)
    palabras_orig = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", sin_citas)
    for i, w in enumerate(palabras_orig):
        wl = w.lower()
        if wl not in _INGLES or w[0].isupper():
            continue
        if genero == "paper" and wl in _INGLES_TECNICO_PAPER:
            continue
        vecinos = palabras_orig[max(0, i - 2): i] + palabras_orig[i + 1: i + 3]
        if any(v[0].isupper() for v in vecinos):
            continue  # parte de un nombre propio («Journal of Economics», «The Clinic»)
        ingles.append(wl)
    if len(ingles) >= 2:
        bloqueantes.append(_bloqueante("palabras_en_ingles",
                                       f"Palabras en inglés fuera de cita: {', '.join(sorted(set(ingles))[:6])}. Escribe todo en español."))
    largo_cerca = []  # cerca del límite: problema leve, no bloqueante
    _es_opinion = genero in ("columna", "editorial")
    _consejo_opinion = (
        "En columna o editorial nunca entregues corto: desarrolla un mecanismo concreto, rebate un contraargumento real "
        "o aterriza el argumento en instituciones y ejemplos públicos chilenos (sin inventar cifras ni anécdotas personales)."
    )
    _consejo_pauta = (
        "Desarrolla cada dato de la pauta sin inventar ni repetir cifras: a quién afecta, qué debe hacer la gente con los "
        "horarios/lugares dados, qué cambia respecto de antes y el contexto de la cita o financiamiento ya entregado. "
        "Si la pauta es breve y ya cubriste todo con oficio sin repetir, entrega limpio antes que rellenar."
    )
    _consejo_largo = _consejo_opinion if _es_opinion else _consejo_pauta
    umbral_bloq_corto = 0.95 if _es_opinion else (0.82 if genero == "noticia" else (0.85 if genero == "reportaje" else 0.90))
    cumple_largo = None
    if min_palabras is not None or max_palabras is not None:
        cumple_largo = ((min_palabras is None or min_palabras <= n_palabras)
                        and (max_palabras is None or n_palabras <= max_palabras))
    if datos and cumple_largo is False:
        corto = min_palabras is not None and n_palabras < min_palabras
        limite = f"mínimo de {min_palabras}" if corto else f"máximo de {max_palabras}"
        bloqueantes.append(_bloqueante("muy_corto" if corto else "muy_largo",
                                       f"El cuerpo tiene {n_palabras} palabras. Respeta el {limite}."))
    elif min_palabras and min_palabras * 0.97 <= n_palabras < min_palabras:
        largo_cerca.append({"tipo": "casi_corto", "categoria": "formato", "penalizacion": 3.0,
                            "fragmento": f"{n_palabras} palabras (mínimo {min_palabras})",
                            "consejo": f"Te faltan {min_palabras - n_palabras} palabras. " + _consejo_largo})
    elif min_palabras and min_palabras * umbral_bloq_corto <= n_palabras < min_palabras:
        falta = min_palabras - n_palabras
        largo_cerca.append({"tipo": "corto", "categoria": "formato",
                            "penalizacion": round(5.0 + 18.0 * falta / min_palabras, 1),
                            "fragmento": f"{n_palabras} palabras (mínimo {min_palabras})",
                            "consejo": f"Faltan unas {falta} palabras. " + _consejo_largo})
    elif min_palabras and n_palabras < min_palabras:
        faltan = min_palabras - n_palabras
        bloqueantes.append(_bloqueante(
            "muy_corto",
            f"{n_palabras} palabras; el mínimo es {min_palabras}. Agrega unas {faltan} palabras sin cortar lo que ya está. "
            + _consejo_largo))
    if not datos and max_palabras and max_palabras < n_palabras <= max_palabras * 1.03:
        largo_cerca.append({"tipo": "casi_largo", "categoria": "formato", "penalizacion": 3.0,
                            "fragmento": f"{n_palabras} palabras (máximo {max_palabras})",
                            "consejo": f"Sobran {n_palabras - max_palabras} palabras: corta una frase de relleno."})
    elif not datos and max_palabras and n_palabras > max_palabras:
        bloqueantes.append(_bloqueante("muy_largo", f"{n_palabras} palabras; el máximo es {max_palabras}. Corta repeticiones y relleno."))
    final = normal.rstrip()
    if genero in ("correo", "chat", "comunicado", "reescritura"):
        final = parrafos_firma(final) or final
    if final and formato != "json" and final[-1] not in ".!?…»\"”)":
        bloqueantes.append(_bloqueante("termina_cortado", "El texto no termina en una oración completa.", normal,
                                       max(0, len(final) - 40), len(final)))
    if json_cadenas is not None:
        bucles = [b for cad in json_cadenas for b in _detectar_bucle(tokenizar(unicodedata.normalize("NFC", cad)))]
    else:
        bucles = _detectar_bucle(tokens)
    if bucles:
        bloqueantes.append(_bloqueante("bucle", f"Secuencia repetida 3+ veces: «{bucles[0]}». Reescribe sin repetir."))
    texto_oraciones = re.sub(r"^\s*-{3,}\s*$", "", normal, flags=re.M) if genero == "x" else normal
    oraciones = dividir_oraciones(texto_oraciones)
    vistas = Counter(plegar(o).strip() for o in oraciones if len(o.split()) >= 6)
    duplicadas = [o for o, c in vistas.items() if c > 1]
    if duplicadas:
        bloqueantes.append(_bloqueante("oracion_repetida", f"Oración repetida: «{duplicadas[0][:80]}». Ninguna oración va dos veces."))

    # --- Catálogo de clichés ----------------------------------------------
    problemas = list(largo_cerca)
    if len(ingles) == 1:
        problemas.append({"tipo": "palabra_en_ingles", "categoria": "registro", "penalizacion": 4.0, "fragmento": ingles[0],
                          "consejo": "Palabra en inglés fuera de cita: usa la española."})
    parrafos = dividir_parrafos(texto_oraciones)
    minus_sin_citas = sin_citas.lower()
    pleg_sin_citas = plegar(minus_sin_citas)
    factores = CALIBRACION.get("patrones") or {}
    fin_primero = len(parrafos[0]) if parrafos else 0
    ini_ultimo = len(normal) - len(parrafos[-1]) if len(parrafos) > 1 else len(normal) + 1
    pleg_pauta_cliche = plegar(pauta) if (pauta and genero != "reescritura") else ""
    for comp, es_registro in ((_COMP_CATALOGO, False), (_COMP_REGISTRO, True)):
        for pid, cat, peso, rx, consejo in comp:
            if genero == "chat" and cat == "caricatura":
                continue
            if genero == "paper" and pid == "robusto":
                continue
            objetivo = minus_sin_citas if cat == "voseo" else pleg_sin_citas
            for m in rx.finditer(objetivo):
                if not es_registro and cat == "lexico_ia" and pleg_pauta_cliche and m.group() in pleg_pauta_cliche:
                    continue
                w = peso * float(factores.get(pid, 1.0))
                if cat == "apertura_inflada" and m.start() < fin_primero:
                    w *= 1.5
                if cat == "cierre_sermon" and m.start() >= ini_ultimo:
                    w *= 1.5
                problemas.append({
                    "tipo": pid, "categoria": cat, "linea": _linea_de(normal, m.start()),
                    "fragmento": _fragmento(normal, m.start(), m.end()), "penalizacion": round(w * 2.0, 2), "consejo": consejo,
                })

    # Conectores al inicio: más de 2 seguidos o más del 20 %.
    con = [o for o in oraciones if _CONECTORES.search(plegar(o))]
    if len(oraciones) >= 6 and len(con) / len(oraciones) > 0.2:
        problemas.append({"tipo": "exceso_conectores", "categoria": "estructura", "penalizacion": 4.0,
                          "fragmento": " / ".join(o.split(",")[0][:30] for o in con[:4]),
                          "consejo": f"{len(con)} de {len(oraciones)} oraciones parten con conector. Borra la mayoría."})
    rayas = _RE_RAYA.findall(normal)
    if len(rayas) >= 2 and len(rayas) * 100.0 / max(n_palabras, 1) > 0.25:
        problemas.append({"tipo": "rayas", "categoria": "estructura", "penalizacion": min(8.0, 1.5 * len(rayas)),
                          "fragmento": f"{len(rayas)} rayas",
                          "consejo": "Las rayas (—) como paréntesis delatan a un LLM. Usa comas o una oración nueva."})
    # Staccato teatral: tres o más oraciones seguidas de 6 palabras o menos.
    racha, peor = 0, 0
    for o in oraciones:
        corta = len(tokenizar(o)) <= 6 and o.rstrip()[-1:] in ".!?…"
        racha = racha + 1 if corta else 0
        peor = max(peor, racha)
    if peor >= 3 and genero not in ("chat", "correo", "minuta", "x"):
        problemas.append({"tipo": "staccato", "categoria": "estructura", "penalizacion": 4.0,
                          "fragmento": f"{peor} oraciones cortas seguidas",
                          "consejo": "Tres frases cortas seguidas («Nadie habló. Nadie se movió.») es teatro de LinkedIn. Une dos."})
    # Broetry de LinkedIn: mayoría de párrafos de una sola oración corta.
    if genero == "linkedin" and len(parrafos) >= 5:
        cortos_1 = sum(1 for p in parrafos if len(dividir_oraciones(p)) == 1 and len(tokenizar(p)) <= 12)
        if cortos_1 / len(parrafos) >= 0.65:
            problemas.append({"tipo": "broetry_linkedin", "categoria": "estructura", "penalizacion": 4.0,
                              "fragmento": f"{cortos_1} de {len(parrafos)} párrafos son de una línea",
                              "consejo": "Demasiados párrafos de una línea («broetry» de LinkedIn). Agrupa en párrafos de 2 o 3 oraciones."})
    # Título suelto en la primera línea (sin markdown), salvo correo/minuta/comunicado/x/paper o cuando se permite markdown.
    if parrafos and not permitir_markdown and genero not in ("correo", "minuta", "comunicado", "x", "paper") and formato != "json":
        p0 = parrafos[0]
        if "\n" not in p0 and not p0.lstrip().startswith("#") and len(p0.split()) <= 14 and p0[-1:] not in ".!?…»\"”:" and len(parrafos) > 1:
            problemas.append({"tipo": "titulo_no_pedido", "categoria": "formato", "linea": 1, "fragmento": p0[:80],
                              "penalizacion": 6.0, "consejo": "La primera línea parece un título. Si no lo pidieron, bórralo."})

    # Escenario X: verificación de 280 chars por post, slop de hilos y redundancia
    x_posts_meta = None
    if genero == "x" and formato != "json":
        prob_x, bloq_x, x_posts_meta = _revisar_escenario_x(normal, pauta=pauta, max_chars_post=max_chars_post or 280)
        problemas.extend(prob_x)
        bloqueantes.extend(bloq_x)

    # Métricas de segunda generación (anti-saturación Frontier / Track B-v2)
    # 1) Glosa didáctica: abuso de sobre-explicaciones pedagógicas fuera de paper
    if genero != "paper" and formato != "json":
        glosas = list(_RE_GLOSA_DIDACTICA.finditer(pleg_sin_citas))
        if (n_palabras < 600 and len(glosas) >= 2) or len(glosas) >= 4:
            problemas.append({
                "tipo": "glosa_didactica",
                "categoria": "estilo",
                "linea": _linea_de(normal, glosas[0].start()),
                "fragmento": " / ".join(g.group() for g in glosas[:4]),
                "penalizacion": round(min(8.0, 2.0 * len(glosas)), 2),
                "consejo": "Abuso de glosas didácticas («es decir», «dicho de otro modo», «esto significa que»). No sobre-expliques lo que el lector ya entendió.",
            })
    # 2) Cierre simétrico en espejo en columnas/editoriales
    if genero in ("columna", "editorial", "auto") and parrafos and formato != "json":
        ult_par = enmascarar_citas(parrafos[-1])
        m_sim = _RE_CIERRE_SIMETRICO.search(plegar(ult_par))
        if m_sim:
            ini_ult = max(0, normal.rfind(parrafos[-1]))
            problemas.append({
                "tipo": "cierre_simetrico",
                "categoria": "cierre_sermon",
                "linea": _linea_de(normal, ini_ult + m_sim.start()),
                "fragmento": _fragmento(normal, ini_ult + m_sim.start(), ini_ult + m_sim.end()),
                "penalizacion": 3.5,
                "consejo": "Cierre simétrico en espejo («no basta con X; también se requiere Y» o «si…, entonces…; si no…»). Cierra con una sola consecuencia, plazo o dato concreto.",
            })
    # 3) Primera persona indebida en editorial
    if genero == "editorial" and formato != "json":
        pauta_es_firmante = bool(
            pauta and re.search(r"\b(?:el diario firma|este diario firma|somos firmantes|en primera persona|como firmante)\b", plegar(pauta))
        )
        if not pauta_es_firmante:
            m_1p = _RE_EDITORIAL_1P.search(pleg_sin_citas)
            if m_1p:
                problemas.append({
                    "tipo": "editorial_primera_persona",
                    "categoria": "postura",
                    "linea": _linea_de(normal, m_1p.start()),
                    "fragmento": _fragmento(normal, m_1p.start(), m_1p.end()),
                    "penalizacion": 4.0,
                    "consejo": "Primera persona indebida en un editorial («creemos», «firmamos», «nuestra carta»). Un editorial habla con voz institucional limpia en tercera persona.",
                })

    cobertura_pauta = None
    if pauta:
        fidelidad = revisar_fidelidad(normal, pauta, genero="reportaje" if datos else genero)
        if datos:
            for problema in fidelidad:
                problema["categoria"] = "fidelidad"
        problemas.extend(fidelidad)
        if genero == "paper":
            prob_citas, bloq_citas = _revisar_citas_paper(normal, pauta)
            problemas.extend(prob_citas)
            bloqueantes.extend(bloq_citas)
        if genero in _GENEROS_FIDELIDAD_ENTIDADES:
            cobertura_pauta = revisar_cobertura_pauta(normal, pauta)
            if cobertura_pauta and cobertura_pauta["faltantes"]:
                for f_item in cobertura_pauta["faltantes"][:3]:
                    problemas.append({
                        "tipo": "hecho_omitido", "categoria": "fidelidad", "penalizacion": 3.0,
                        "fragmento": f"falta «{f_item}» de la pauta",
                        "consejo": f"La pauta incluye «{f_item}» y no aparece en el borrador. Inclúyelo con exactitud.",
                    })
    # Repetición de cifras como relleno en 3+ párrafos distintos (excluye años 1900–2099 y códigos tipo T-350).
    if not datos and len(parrafos) >= 3 and formato != "json":
        cifras_por_par = Counter()
        for par in parrafos:
            unicas = {
                _normalizar_numero(x)
                for x in re.findall(r"(?<![A-Za-z-])\b\d+(?:[.,]\d+)*\b", par)
                if len(_normalizar_numero(x)) >= 2 and not re.fullmatch(r"(?:19|20)\d{2}", _normalizar_numero(x))
            }
            cifras_por_par.update(unicas)
        rep = [c for c, cnt in cifras_por_par.items() if cnt >= 3]
        if len(rep) >= 2 or any(cifras_por_par[c] >= 4 for c in rep):
            problemas.append({
                "tipo": "repeticion_datos", "categoria": "estructura", "penalizacion": 3.0,
                "fragmento": f"cifra repetida en 3+ párrafos: {', '.join(rep[:3])}",
                "consejo": "Repites los mismos datos en varios párrafos como relleno. Dilos una vez y avanza.",
            })
    # Tautología entre párrafos en noticias/reportajes con pauta: detecta relleno que parafrasea los mismos hechos.
    if genero in ("noticia", "reportaje") and pauta and len(parrafos) >= 4 and formato != "json":
        _stop_taut = frozenset(
            "para como pero sobre entre desde hasta donde cuando mientras segun ademas tambien solo "
            "esta este estos estas ese esa esos esas sera seran fueron tiene tienen haber habia "
            "hacer dijo señalo explico indico agrego aseguro afirmo conto informo".split()
        )
        sets_par = [
            {w for w in re.findall(r"[a-zñ]{4,}", plegar(par)) if w not in _stop_taut}
            for par in parrafos
            if len(par.split()) >= 14
        ]
        if len(sets_par) >= 4:
            pares_jac = []
            for i in range(len(sets_par)):
                for j in range(i + 1, len(sets_par)):
                    u = sets_par[i] | sets_par[j]
                    if u:
                        pares_jac.append(len(sets_par[i] & sets_par[j]) / len(u))
            pares_jac.sort(reverse=True)
            if len(pares_jac) >= 2:
                top2 = (pares_jac[0] + pares_jac[1]) / 2.0
                if pares_jac[0] >= 0.32 and top2 >= 0.30:
                    problemas.append({
                        "tipo": "tautologia_parrafo", "categoria": "estructura", "penalizacion": 3.5,
                        "fragmento": f"solapamiento léxico alto entre párrafos ({top2:.2f})",
                        "consejo": "Varios párrafos repiten los mismos hechos con otras palabras para alargar. Di cada dato una sola vez.",
                    })
    # Mezcla de trato (tú y usted en el mismo correo o comunicado, fuera de citas).
    if genero in ("correo", "comunicado"):
        m_tu = _RE_TUTEO_TRATO.search(pleg_sin_citas)
        m_ud = _RE_USTED_TRATO.search(pleg_sin_citas)
        if m_tu and m_ud:
            problemas.append({
                "tipo": "mezcla_trato", "categoria": "registro", "penalizacion": 3.5,
                "linea": _linea_de(normal, m_tu.start()),
                "fragmento": f"«{m_ud.group()}» + «{m_tu.group()}»",
                "consejo": "Mezclas trato de usted y tuteo en el mismo mensaje. Elige uno y mantenlo de principio a fin.",
            })
    # Preguntas retóricas en noticia o editorial (fuera de citas).
    if genero in ("noticia", "editorial") and "?" in sin_citas:
        problemas.append({"tipo": "pregunta_en_noticia", "categoria": "estructura", "penalizacion": 3.0,
                          "fragmento": "pregunta fuera de cita",
                          "consejo": f"Una {genero} informa o argumenta; no le hace preguntas retóricas al lector. Afirma."})

    # --- Firma estadística --------------------------------------------------
    lex_pauta = set(_tokens_lexico(plegar(pauta))) if pauta else set()
    # Anti-Goodhart: acumulación de jerga corporativa/abstracta (incluso cambiando sinónimos).
    comodin_hits = [t for t in _tokens_lexico(pleg) if t in _FAMILIA_COMODIN and t not in lex_pauta]
    if len(comodin_hits) >= 5 and (len(comodin_hits) * 100.0 / max(n_palabras, 30)) > 3.2:
        top_c = ", ".join(w for w, _ in Counter(comodin_hits).most_common(5))
        problemas.append({
            "tipo": "jerga_corporativa_acumulada", "categoria": "lexico_ia", "penalizacion": 4.0,
            "fragmento": f"{len(comodin_hits)} comodines abstractos ({top_c})",
            "consejo": "Acumulación de sustantivos abstractos de consultora/LLM. Reemplázalos por acciones, personas y hechos concretos.",
        })
    rasgos = extraer_rasgos(texto_oraciones, lex_pauta, permitir_markdown=(permitir_markdown or genero in ("minuta", "paper")))
    # Anti-Goodhart: detectar sobre-optimización artificial de signos y adverbios que inflan el logit.
    if formato != "json" and n_palabras >= 40:
        if rasgos["mente_100"] > 2.2:
            problemas.append({
                "tipo": "exceso_mente", "categoria": "estructura", "penalizacion": 3.5,
                "fragmento": f"{rasgos['mente_100']:.1f} adverbios -mente por 100 pal.",
                "consejo": "Exceso de adverbios en -mente (señal de sobre-optimización). Borra los que sobren o cuantifica.",
            })
        if genero == "paper":
            sin_paren_pc = re.sub(r"\([^()\n]*\)", "", normal)
            pc_fuera = sin_paren_pc.count(";")
            pc_100 = pc_fuera * 100.0 / max(n_palabras, 30)
            if pc_fuera >= 4 and pc_100 > 1.50:
                problemas.append({
                    "tipo": "exceso_punto_coma", "categoria": "estructura", "penalizacion": 3.0,
                    "fragmento": f"{pc_100:.1f} puntos y coma fuera de paréntesis por 100 pal.",
                    "consejo": "Demasiado punto y coma fuera de citas (p90 académico = 1,20). Corta con punto seguido.",
                })
        elif normal.count(";") >= 3 and rasgos["punto_coma_100"] > 0.80:
            problemas.append({
                "tipo": "exceso_punto_coma", "categoria": "estructura", "penalizacion": 3.0,
                "fragmento": f"{rasgos['punto_coma_100']:.1f} puntos y coma por 100 pal.",
                "consejo": "Demasiado punto y coma para prosa chilena (p90 = 0,48). Corta con punto seguido.",
            })
        if rasgos["triadas_100"] > 0.9:
            problemas.append({
                "tipo": "exceso_triadas", "categoria": "estructura", "penalizacion": 3.0,
                "fragmento": f"{rasgos['triadas_100']:.1f} tríadas por 100 pal.",
                "consejo": "Demasiadas enumeraciones de tres («X, Y y Z»). Elige el elemento que importa.",
            })
        if genero in ("columna", "editorial", "noticia", "auto") and rasgos["inicio_articulo"] == 0.0 and (
            (len(oraciones) >= 12 and rasgos["inicio_complemento"] >= 0.45)
            or (len(oraciones) >= 8 and rasgos["inicio_complemento"] >= 0.55)
        ):
            problemas.append({
                "tipo": "purga_articulos", "categoria": "estructura", "penalizacion": 3.0,
                "fragmento": f"0 de {len(oraciones)} oraciones parten con artículo ({rasgos['inicio_complemento']:.0%} con complemento)",
                "consejo": "Ninguna oración parte con artículo (El/La/Los/Las/Un/Una) y predominan aperturas forzadas con preposición. Deja entradas naturales cuando corresponda.",
            })
        if genero in ("columna", "editorial") and n_palabras > 350 and rasgos["ratio_accion_copula"] < 0.65 and rasgos["anclas_100"] < 0.45:
            problemas.append({
                "tipo": "prosa_plana", "categoria": "estilo", "penalizacion": 2.0,
                "fragmento": f"acción/cópula {rasgos['ratio_accion_copula']:.2f} · anclas {rasgos['anclas_100']:.2f}/100",
                "consejo": "Prosa plana o abstracta para opinión (pocos verbos de acción frente a ser/estar y casi sin anclas concretas). Aterriza al menos un párrafo con un hecho verificable.",
            })
    neutros = set()
    if genero in ("chat", "correo", "linkedin", "minuta", "comunicado", "x"):  # normas de ritmo calibradas en prensa
        neutros |= {"media_oracion", "oraciones_parrafo", "comas_oracion", "frac_cortas", "frac_largas",
                    "cv_parrafo", "cv_oracion", "punto_coma_100", "parentesis_100", "propios_100"}
    if genero == "x":
        neutros |= {"dos_puntos_100", "inicio_articulo", "inicio_complemento"}
    if genero in ("linkedin", "minuta", "comunicado", "x", "paper"):
        neutros.add("comillas_100")
    if pauta:
        if not _RE_COMILLAS.search(pauta) and not re.search(r"[\"“”«»]", pauta):
            neutros.add("comillas_100")
        if not re.search(r"\d", pauta):
            neutros.add("cifras_100")
    perfil_usado = "reportaje" if datos else genero if genero in PERFILES_GENERO else ("prensa" if genero in ("auto", "reescritura") else genero)
    p_humano, aportes = firma_estadistica(rasgos, neutros, perfil=perfil_usado)
    marcadas = []
    lex = CALIBRACION.get("lexico") or {}
    if lex:
        conteo = Counter(t for t in _tokens_lexico(pleg) if lex.get(t, 0) > 0.8 and t not in lex_pauta)
        marcadas = [f"{w}×{c}" if c > 1 else w for w, c in conteo.most_common(10)]
    estilo = []
    for a in (aportes if formato != "json" else []):
        if a["aporte"] > -0.15:
            continue
        lo, hi = a.get("humano_p10"), a.get("humano_p90")
        if lo is not None and hi is not None and lo <= a["valor"] <= hi:
            continue  # dentro del rango humano típico: no hay nada que corregir
        if a["rasgo"] == "lexico_ia" and not marcadas:
            continue
        nombre, bajo, alto = DESCRIPCION_RASGOS.get(a["rasgo"], (a["rasgo"], "", ""))
        consejo = bajo if a["z"] < 0 else alto
        if not consejo:
            continue
        if a["rasgo"] == "lexico_ia":
            consejo += " Palabras: " + ", ".join(marcadas) + "."
        rango = ""
        if a.get("humano_p10") is not None:
            rango = f" (humano típico {a['humano_p10']}–{a['humano_p90']})"
        estilo.append({"tipo": "estilo:" + a["rasgo"], "categoria": "firma", "penalizacion": round(-a["aporte"] * 4, 2),
                       "fragmento": f"{nombre}: {a['valor']}{rango}", "consejo": consejo})

    # --- Nota ----------------------------------------------------------------
    # La firma se entrenó con textos de 120+ palabras: en textos breves pesa menos.
    peso_firma = min(1.0, n_palabras / 200.0) if formato != "json" else 0.0
    pen_firma = (1.0 - p_humano) * 40.0 * peso_firma if CALIBRACION.get("rasgos") else 0.0
    pen_catalogo = min(40.0, sum(p["penalizacion"] for p in problemas
                                 if not datos or p.get("categoria") != "fidelidad"))
    bloq_estilo = [b for b in bloqueantes if not datos or b["tipo"] not in {"muy_corto", "muy_largo", "largo_resumen"}]
    pen_bloq = sum(b["penalizacion"] for b in bloq_estilo)
    nota = max(0.0, 100.0 - pen_firma - pen_catalogo - pen_bloq)
    nota = int(round(nota))
    umbral = umbral if umbral is not None else int(CALIBRACION.get("umbral_aprobado", 75))
    alertas = [dict(p, capa="cuerpo") for p in problemas + bloqueantes
               if p.get("categoria") == "fidelidad" or p["tipo"].endswith("no_en_pauta")]
    alertas.extend(_contrastar_evidencia(evidencia, {"cuerpo": normal, **capas}))
    if datos:
        if pauta:
            alertas.extend(_contrastar_oraciones(normal, pauta, "cuerpo"))
        for capa, pieza in capas.items():
            referencia = pauta or normal
            alertas.extend(dict(p, capa=capa) for p in revisar_fidelidad(pieza, referencia, "reportaje"))
            alertas.extend(_contrastar_oraciones(pieza, referencia, capa))
    estado = "pendiente" if alertas else ("sin_alertas" if pauta or evidencia else "sin_verificar")
    estilo_aprobado = nota >= umbral and not bloq_estilo
    aprobado = estilo_aprobado and not bloqueantes and not ((datos or evidencia is not None) and alertas)
    problemas.sort(key=lambda p: -p["penalizacion"])
    estilo.sort(key=lambda p: -p["penalizacion"])
    resultado = {
        "version": VERSION,
        "calibracion": CALIBRACION.get("version"),
        "perfil_usado": perfil_usado,
        "estado_fidelidad": estado,
        "alertas_fidelidad": alertas,
        "estilo_aprobado": estilo_aprobado,
        "cumple_largo": cumple_largo,
        "palabras_capas": palabras_capas,
        "cumple_largo_resumen": cumple_resumen,
        "nota": nota,
        "umbral": umbral,
        "veredicto": "APROBADO" if aprobado else "CORREGIR",
        "palabras": n_palabras,
        "oraciones": len(oraciones),
        "parrafos": len(parrafos),
        "prob_humano": round(p_humano, 3),
        "desglose": {"firma_estadistica": round(-pen_firma, 1), "cliches_y_estructura": round(-pen_catalogo, 1),
                     "bloqueantes": round(-pen_bloq, 1)},
        "cobertura_pauta": cobertura_pauta,
        "bloqueantes": bloqueantes,
        "problemas": problemas,
        "estilo": estilo,
        "rasgos": {k: round(v, 4) for k, v in rasgos.items()},
    }
    if x_posts_meta is not None:
        resultado["x_posts"] = x_posts_meta
    return resultado


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _imprimir(r, detalle=False):
    marca = "✔" if r["veredicto"] == "APROBADO" else "✘"
    nb = len(r["bloqueantes"])
    cond = "sin bloqueantes" if not nb else f"{nb} bloqueante{'s' if nb > 1 else ''}: corrígelos primero"
    print(f"NOTA {r['nota']}/100  {marca} {r['veredicto']} (umbral {r['umbral']}, {cond})")
    d = r["desglose"]
    print(f"  firma estadística {d['firma_estadistica']:+.0f} (prob. humano {r['prob_humano']:.2f}) · "
          f"clichés/estructura {d['cliches_y_estructura']:+.0f} · bloqueantes {d['bloqueantes']:+.0f}")
    print(f"  {r['palabras']} palabras · {r['oraciones']} oraciones · {r['parrafos']} párrafos")
    largo = {True: "cumple", False: "fuera de rango", None: "sin rango"}[r["cumple_largo"]]
    print(f"  Fidelidad: {r['estado_fidelidad']} · largo literal: {largo}")
    if r["palabras_capas"]:
        print("  Palabras por pieza · " + " · ".join(f"{k} {n}" for k, n in r["palabras_capas"].items()))
    for alerta in r["alertas_fidelidad"]:
        print(f"  - [{alerta['capa']}] {alerta.get('fragmento', '')} → {alerta['consejo']}")
    if r["bloqueantes"]:
        print("\nBLOQUEANTES (corrige todos):")
        for b in r["bloqueantes"]:
            donde = f"L{b['linea']} " if "linea" in b else ""
            frag = f" «{b['fragmento']}»" if b.get("fragmento") else ""
            print(f"  - {donde}[{b['tipo']}]{frag}\n      → {b['consejo']}")
    if r["problemas"]:
        print("\nCLICHÉS Y ESTRUCTURA (de mayor a menor costo):")
        for p in r["problemas"][:15]:
            donde = f"L{p['linea']} " if p.get("linea") else ""
            print(f"  - {donde}[{p['tipo']} −{p['penalizacion']:g}] «{p['fragmento']}»\n      → {p['consejo']}")
        if len(r["problemas"]) > 15:
            print(f"  … y {len(r['problemas']) - 15} más (usa --json para verlos todos)")
    if r["estilo"]:
        print("\nFIRMA ESTADÍSTICA (rasgos que te alejan de la prosa humana chilena):")
        for e in r["estilo"][:6]:
            print(f"  - {e['fragmento']}\n      → {e['consejo']}")
    if detalle:
        print("\nRASGOS:")
        for k, v in r["rasgos"].items():
            print(f"  {k:22s} {v}")
    if r["veredicto"] == "APROBADO" and not r["problemas"]:
        print("\nSin problemas que corregir.")


def main(argv=None, *, al_revisar=None):
    p = argparse.ArgumentParser(description="Revisor determinista de prosa en español de Chile (Skill escritura-chilena-humana).")
    p.add_argument("archivo", help="Ruta del texto, o - para leer de stdin")
    p.add_argument("--genero", default="auto", choices=["auto", "noticia", "columna", "editorial", "reportaje", "reportaje_datos", "correo", "reescritura", "chat", "linkedin", "minuta", "comunicado", "x", "paper"])
    p.add_argument("--palabras", type=int, help="Largo pedido; acepta ±10 %%")
    p.add_argument("--min", type=int, dest="minimo")
    p.add_argument("--max", type=int, dest="maximo")
    p.add_argument("--min-resumen", type=int, help="Mínimo explícito de palabras del resumen en reportaje_datos")
    p.add_argument("--max-resumen", type=int, help="Máximo explícito de palabras del resumen en reportaje_datos")
    p.add_argument("--max-chars-post", type=int, default=None, help="Máximo de caracteres por post (por defecto 280 en --genero x)")
    p.add_argument("--pauta", help="Archivo con la pauta o el encargo, para revisar cifras y citas")
    p.add_argument("--evidencia", help="JSON con hechos, fuente y reglas por capa")
    p.add_argument("--capas", help="JSON con titulo, bajada, grafico o resumen")
    p.add_argument("--formato", choices=["prosa", "json"], default="prosa")
    p.add_argument("--permitir-markdown", action="store_true", help="Si el encargo pidió títulos o listas")
    p.add_argument("--umbral", type=int)
    p.add_argument("--json", action="store_true", help="Salida JSON para agentes")
    p.add_argument("--detalle", action="store_true", help="Muestra todos los rasgos medidos")
    a = p.parse_args(argv)
    texto = sys.stdin.read() if a.archivo == "-" else open(a.archivo, encoding="utf-8").read()
    minimo, maximo = a.minimo, a.maximo
    if a.palabras:
        minimo = minimo or int(a.palabras * 0.9)
        maximo = maximo or int(math.ceil(a.palabras * 1.1))
    pauta = open(a.pauta, encoding="utf-8").read() if a.pauta else None
    def objeto(ruta):
        if ruta is None:
            return None
        with open(ruta, encoding="utf-8") as archivo:
            valor = json.load(archivo)
        if not isinstance(valor, dict):
            raise ValueError(f"{ruta} debe contener un objeto JSON")
        return valor

    try:
        r = revisar(texto, genero=a.genero, min_palabras=minimo, max_palabras=maximo, pauta=pauta,
                    permitir_markdown=a.permitir_markdown, formato=a.formato if a.formato == "json" else None,
                    umbral=a.umbral, max_chars_post=a.max_chars_post, evidencia=objeto(a.evidencia),
                    capas=objeto(a.capas), min_resumen=a.min_resumen, max_resumen=a.max_resumen)
    except (ValueError, OSError) as exc:
        p.error(str(exc))
    if al_revisar:
        al_revisar(texto, r, a.json)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        _imprimir(r, a.detalle)
    return 0 if r["veredicto"] == "APROBADO" else 1


if __name__ == "__main__":
    sys.exit(main())
