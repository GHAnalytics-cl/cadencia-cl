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
import hashlib
import os
import subprocess
from pathlib import Path
import json
import math
import re
import sys
import unicodedata
from collections import Counter

VERSION = "revisar-cl/8.3.0"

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
    "ipc pib tpm uf utm nse hbv simce promedio total validacion balance "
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
        # En «12 por ciento», ciento es parte de la unidad. «Por ciento
        # veinte pesos» sí contiene una cantidad independiente.
        if palabras == ["ciento"] and i and toks[i-1][0] == "por" and (
                re.search(r"\d\s+por\s+$", pleg[max(0, ini-24):ini])
                or (i >= 2 and toks[i-2][0] in _PALABRAS_NUM)):
            i += 1
            continue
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

_ANO_CITA = r"(?:19|20)\d{2}[a-z]?\b"
_ANOS_CITA = rf"(?P<anos>{_ANO_CITA}(?:\s*,\s*{_ANO_CITA})*)"
_PALABRA_CITA = r"[A-ZÁÉÍÓÚÑÜ][A-Za-zÁÉÍÓÚÑÜáéíóúñü'’\u0300-\u036f‐‑-]+"
_PARTICULA_CITA = r"(?:(?:[Dd]e(?:\s+(?:la|los|las))?|[Dd]el|[Vv]an|[Vv]on)\s+)?"
_APELLIDO_CITA = (
    rf"{_PARTICULA_CITA}{_PALABRA_CITA}(?:[ \t]+{_PARTICULA_CITA}{_PALABRA_CITA}){{0,6}}"
    r"(?:\s*,(?:\s*[A-ZÁÉÍÓÚÑÜ]\.){1,3})?"
)
# Solo una firma institucional puede incluir «en». En «Pérez en Soto (2021)»
# la cita corresponde a Soto y no a una obra en coautoría.
_INSTITUCION_CITA = (
    r"(?:Fundación|Asociación|Instituto|Centro|Consejo|Red|Programa|Oficina|Observatorio)"
    rf"(?:[ \t]+{_PARTICULA_CITA}{_PALABRA_CITA}){{0,4}}[ \t]+en[ \t]+{_APELLIDO_CITA}"
)
_FIRMA_CITA = rf"(?:{_INSTITUCION_CITA}|{_APELLIDO_CITA})"
_AUTOR_CITA = (
    rf"(?P<autor>{_FIRMA_CITA}"
    rf"(?:(?:\s*,\s*{_APELLIDO_CITA}){{0,5}},?\s+(?:y|&|e|and)\s+{_APELLIDO_CITA}|\s+et\s+al\.?)?)"
)
# Una sigla queda vinculada a la institución de esa entrada y a sus años.
# Un paréntesis con cifras o una nota editorial no constituyen una sigla.
_SIGLA_CITA = r"[A-ZÁÉÍÓÚÑÜ][A-Za-zÁÉÍÓÚÑÜáéíóúñü0-9-]{1,15}"
_ALIAS_CITA = rf"(?:[ \t]*(?:\[(?P<sigla>{_SIGLA_CITA})\]|\((?P<abrevia>{_SIGLA_CITA})\)))?"
_RE_CITA_PAREN_SEG = re.compile(rf"^{_AUTOR_CITA}{_ALIAS_CITA}(?:\s*,\s*|\s+){_ANOS_CITA}(?!\s*[-–]\s*{_ANO_CITA})")
_RE_CITA_NARRATIVA = re.compile(
    rf"\b{_AUTOR_CITA}{_ALIAS_CITA}\s*\(\s*{_ANOS_CITA}"
    r"(?:\s*[,:]\s*(?:pp?\.\s*\d+(?:[-–]\d+)?|\d+))?\s*\)"
)
_RE_PREFIJO_CITA = re.compile(r"^(?:(?:véase|vease|ver|cfr\.?|cf\.?|p\.?\s*ej\.?,?|ej\.?,?|por ejemplo,?|en|según|segun|citado en|cit\.\s*en)\s+)+", re.I)


def _autores_clave(autor_bruto):
    """Conserva el orden, la coautoría y la diferencia entre 'Pérez' y 'Pérez et al.'."""
    normal = unicodedata.normalize("NFC", autor_bruto).replace("’", "'")
    normal = normal.replace("‐", "-").replace("‑", "-")
    claves = []
    for autor in re.finditer(_FIRMA_CITA, normal):
        # «García Soto» es un apellido compuesto. «García y Soto» son dos firmantes.
        # Las partículas también identifican el apellido. Las iniciales tras la coma
        # solo complementan el nombre, como en «Mora, J. y del Río, P.».
        palabras = plegar(autor.group().partition(",")[0]).split()
        if (len(palabras) > 2 and palabras[0] in ("estudio", "informe", "analisis", "trabajo", "articulo")
                and palabras[1] == "de" and palabras[2] not in ("la", "los", "las")):
            palabras = palabras[2:]
        while len(palabras) > 1 and (
            palabras[0] in _NO_AUTOR_CITA or palabras[0] in ("el", "la", "vease", "ver")
        ):
            palabras.pop(0)
        if palabras:
            claves.append(" ".join(palabras))
    if claves and re.search(r"\bet\s+al\.?$", normal):
        claves.append("et al.")
    return tuple(claves)


def _extraer_dois(texto):
    """Retiene los paréntesis propios del DOI y quita los del texto que lo rodea."""
    salida = []
    for m in _RE_DOI.finditer(texto):
        bruto = m.group().rstrip(".,;")
        sobrantes = bruto.count(")") - bruto.count("(")
        while sobrantes > 0 and bruto.endswith(")"):
            bruto = bruto[:-1].rstrip(".,;")
            sobrantes -= 1
        salida.append((bruto.lower(), bruto, m.start(), m.start() + len(bruto)))
    return salida


def _extraer_citas_autor_ano(texto, *, incluir_siglas=False):
    """Extrae citas narrativas y parentéticas con su ubicación en el original."""
    citas = []

    def agregar(m, ini, fin):
        autor = m.group("autor")
        if re.match(r"(?:región|provincia|comuna) de\s", autor, re.I):
            return
        # «El análisis de García (2020)» lleva una preposición de enlace.
        # Un apellido compuesto como «de la Fuente» conserva la partícula.
        if (m.re is _RE_CITA_NARRATIVA and ini and texto[ini - 1].isspace()
                and re.search(r"[a-záéíóúñü]\s+$", texto[max(0, ini - 8):ini])
                and re.match(r"(?:de\s+[A-ZÁÉÍÓÚÑÜ]|del\s+(?:Banco|Instituto|Ministerio|Servicio|Centro|Consejo)\b)", autor)):
            autor = autor.split(maxsplit=1)[1]
        claves = _autores_clave(autor)
        if "," in autor and claves and claves[0] in _NO_AUTOR_CITA:
            # En «En Chile, Pérez y Díaz (2020)», Chile no firma el artículo.
            autor = autor.partition(",")[2].strip()
            claves = _autores_clave(autor)
        if not claves or claves[0] in _NO_AUTOR_CITA:
            return
        for ano in re.findall(_ANO_CITA, m.group("anos")):
            citas.append(((claves, ano), f"{autor} ({ano})", claves, ano, ini, fin))
            sigla = m.group("sigla") or m.group("abrevia")
            if sigla and incluir_siglas:
                alias = (plegar(sigla),)
                citas.append(((alias, ano), f"{sigla} ({ano})", alias, ano, ini, fin))

    for m in re.finditer(r"\(([^()]{5,1024})\)", texto):
        for seg in m.group(1).split(";"):
            mc = _RE_CITA_PAREN_SEG.match(_RE_PREFIJO_CITA.sub("", seg.strip()))
            if mc:
                agregar(mc, m.start(), m.end())

    for m in _RE_CITA_NARRATIVA.finditer(texto):
        agregar(m, m.start(), m.end())
    return citas


def _claves_citas_pauta(pauta):
    """La vecindad de un nombre y una fecha no acredita una referencia."""
    claves = {c[0] for c in _extraer_citas_autor_ano(pauta, incluir_siglas=True)}
    # Listas sin paréntesis del tipo «Referencias: Pérez, 2019; Vera y Soto, 2020».
    for ref in re.split(r"[:;\n]", pauta):
        m = _RE_CITA_PAREN_SEG.fullmatch(ref.strip().lstrip("-• ").rstrip("."))
        if m:
            autores = _autores_clave(m.group("autor"))
            sigla = m.group("sigla") or m.group("abrevia")
            for a in re.findall(_ANO_CITA, m.group("anos")):
                claves.add((autores, a))
                if sigla:
                    claves.add(((plegar(sigla),), a))
    # Una lista de tres o más firmantes admite la forma abreviada con el mismo primer autor.
    abreviadas = {((grupo[0], "et al."), ano) for grupo, ano in claves if len(grupo) >= 3}
    return claves | abreviadas


def _revisar_citas_paper(texto, pauta):
    """Audita citas autor-año y DOIs en ``genero == 'paper'`` contra la pauta."""
    problemas = []
    bloqueantes = []
    citas_pauta_set = _claves_citas_pauta(pauta)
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
    for clave, etiqueta, _, _, ini, fin in _extraer_citas_autor_ano(texto):
        if clave in citas_vistas or clave in citas_pauta_set:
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
# Guion de video (`guion`): separa voz de acotaciones y estima la duración hablada
# ---------------------------------------------------------------------------

PPM_GUION = 150  # adultos chilenos leen en voz alta a 157 palabras/min (U. de Chile); margen para respirar

_G_ACOTACION = re.compile(
    r"^(?:imagen(?:es)?|plano|toma|visual(?:es)?|video|b-?roll|camara|animacion|texto(?: en pantalla)?|rotulo|super|grafica|"
    r"sonido|musica|audio ambiente|sfx|fx|efectos?(?: de sonido)?|titulo|subtitulo|duracion|tiempo|escena|corte|formato|"
    r"nota|verificar|miniatura|descripcion|parte|bloque|transicion|pausa)\b[^:|]{0,40}:", re.I)
_G_PANTALLA = re.compile(r"^(?:texto(?: en pantalla)?|rotulo|super|grafica)\b[^:]{0,20}:\s*", re.I)
_G_VOZ = re.compile(
    r"^(?:voz(?: en off)?|v\.?\s?o\.?|off|narrador[a]?|narracion|locutor[a]?|locucion|a camara|en camara|audio|texto hablado)"
    r"\b\s*(?:\([^)]*\))?\s*:\s*", re.I)
_G_PLANO = re.compile(r"(?m)^[\s*_\[>-]*(?:imagen|plano|visual|video)\b[^:\n]{0,20}:")
_G_PERSONAJE = re.compile(r"^([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9 .]{1,30}|[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?: [A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)?)\s*(?:\([^)]*\))?\s*:\s*")
_G_TIEMPO = re.compile(r"^\(?\d{1,2}:\d{2}(?:\s*(?:[-–—a]|->)\s*\d{1,2}:\d{2})?\)?\s*(?:[-–—:|.]\s*)?|^\d{1,3}\s*[-–—]\s*\d{1,3}\s*(?:s|seg|segundos)\b\.?:?\s*")
_G_ESCENA_LIBRETO = re.compile(r"^\s*(?:\d+\.?\s+)?(?:INT|EXT)\.?(?:\s*/\s*(?:INT|EXT)\.?)?\s+\S", re.M)
_G_NOMBRE_SOLO = re.compile(r"^\s*[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9 .]{1,34}$")
_G_TRAMO = re.compile(r"(\d{1,2}):(\d{2})\s*(?:[-–—a]|->)\s*(\d{1,2}):(\d{2})")
_G_PAUSA = re.compile(r"\b(?:pausa|silencio)\D{0,20}(\d+(?:[.,]\d+)?)\s*s", re.I)
_G_CTA = re.compile(r"\b(?:suscribete|suscribanse|dale (?:un )?like|sigueme|siguenos|activa la campan\w+|comparte este video|"
                    r"dejalo en los comentarios|cuentame en los comentarios)\b")
_G_PIDE_CTA = re.compile(r"\b(?:suscri\w+|like|cta|llamado a la accion|que (?:me |nos )?sigan|comentarios|invit\w+ a)\b")
_G_MOLDES = [(re.compile(rx), consejo) for rx, consejo in (
    (r"^\s*(?:hola\b|bienvenid\w+|en (?:este|el) (?:video|episodio|capitulo)\b|hoy (?:te|les) (?:voy a contar|cuento|contare|traigo)|"
     r"esta es la (?:\w+ )?historia de)", "El arranque presenta el video en vez de contar. Parte con la persona ya metida en el problema."),
    (r"\b(?:sabias que|alguna vez (?:te )?has (?:pensado|preguntado|imaginado)|te has preguntado|imagina(?:te)? por un (?:momento|segundo))\b",
     "Pregunta de carnada. Muestra el hecho que despierta la duda."),
    (r"\blo que (?:paso|ocurrio|sucedio|vino|descubrio|encontro)(?: \w+)? (?:despues|a continuacion|luego)\b"
     r"|\baqui (?:es donde )?(?:viene|empieza|comienza) lo (?:interesante|bueno|mejor|increible|extrano)\b"
     r"|\baqui es donde (?:todo|la historia) cambia\b|\bquedate hasta el final\b|\blo que nadie te (?:cuenta|conto|dijo|dice)\b"
     r"|\bno (?:lo )?vas a creer\b|\bte (?:sorprendera|va a sorprender|dejara sin palabras|volara la cabeza)\b",
     "Anuncias que viene algo bueno. Borra el anuncio y pon el hecho."),
    (r"\bnadie (?:se )?(?:lo )?(?:imagin\w+|esperaba)\b|\btodo (?:cambio|cambiaria) (?:cuando|para siempre|en un segundo|es[ae] \w+)\b"
     r"|\bcambi\w+ (?:su|la|mi|sus) vidas? para siempre\b|\b(?:nada|nunca) (?:volvio|volveria) a ser (?:igual|(?:el|la|lo) mism\w)\b"
     r"|\b(?:el destino|la vida) (?:le |les )?tenia otros planes\b|\by entonces\W{1,4}(?:el )?silencio\b|\blo que no sabia\w* (?:era|es) que\b",
     "Giro de plantilla. Di el hecho del giro con una frase simple."),
)]
_G_MORALEJA = re.compile(
    r"\b(?:a veces,? (?:los|las|lo|la|el|un|una|basta|solo)|porque al final|al final(?: del dia)?,? lo que importa|nos (?:ensena|recuerda|demuestra)|"
    r"(?:los )?(?:verdaderos |grandes )?heroes|moraleja|la (?:gran |verdadera )?leccion|nunca es tarde para|vale la pena recordar)\b")
_G_SIGNO = re.compile(r"[%$&]|\bN°|\b(?:km|kg|hrs?|mts?|m2|cm|aprox|etc)\b\.?|\b\d{1,3}(?:\.\d{3})+\b")
_G_CAUSA = re.compile(r"\b(?:formaliz|imputad|presunt|absuel|absolv|sobrese|sentencia|acusad)\w*")
_G_CAUSA_DICHA = re.compile(r"\b(?:formaliz|imputad|presunt|absuel|absolv|sobrese|sentenci|acusa|investig|conden|culpable|tribunal|juicio|fiscal)\w*")


def _palabras_de_numero(n):
    """Cuántas palabras toma decir un entero: 1987 → «mil novecientos ochenta y siete» = 5."""
    if n <= 30 or n == 100:
        return 1
    if n < 100:
        return 1 if n % 10 == 0 else 3
    if n < 1000:
        return 1 + (_palabras_de_numero(n % 100) if n % 100 else 0)
    if n < 10 ** 6:
        miles, resto = divmod(n, 1000)
        return (0 if miles == 1 else _palabras_de_numero(miles)) + 1 + (_palabras_de_numero(resto) if resto else 0)
    millones, resto = divmod(n, 10 ** 6)
    return _palabras_de_numero(millones) + 1 + (_palabras_de_numero(resto) if resto else 0)


def palabras_habladas(texto):
    """Palabras que se pronuncian: expande cifras, horas, decimales, pesos y porcentajes."""
    total = 0
    for tok in _RE_PALABRA.findall(texto):
        if not tok[0].isdigit():
            total += 1
            continue
        limpio = re.sub(r"[.,](?=\d{3}(?:\D|$))", "", tok) if ":" not in tok else tok
        partes = [int(x) for x in re.split(r"[:.,]", limpio) if x]
        total += sum(_palabras_de_numero(x) for x in partes if x or len(partes) == 1)
        if len(partes) == 2 and ":" not in tok:
            total += 1  # «coma»
    return total + texto.count("$") + 2 * texto.count("%")


def leer_guion(texto):
    """Separa lo que se dice de lo que se ve u oye. ``voz`` conserva el número de línea del original."""
    pantalla, pausas = [], 0.0
    tramos = []  # (línea, segundos declarados)
    for m in _G_TRAMO.finditer(texto):
        a, b, c, d = map(int, m.groups())
        if (c * 60 + d) > (a * 60 + b) and re.match(r"[\s|\[(*_#>]*$", texto[texto.rfind("\n", 0, m.start()) + 1:m.start()]):
            tramos.append((_linea_de(texto, m.start()), (c * 60 + d) - (a * 60 + b)))

    def acotar(m):
        nonlocal pausas
        interior = m.group()[1:-1].strip()
        p = _G_PANTALLA.match(plegar(interior))
        if p:
            pantalla.append((_linea_de(texto, m.start()), interior[p.end():].strip(" \"“”«»")))
        s = _G_PAUSA.search(plegar(interior))
        if s:
            pausas += float(s.group(1).replace(",", "."))
        return "\n" * m.group().count("\n")

    planos = len(_G_PLANO.findall(plegar(texto)))
    cuerpo = re.sub(r"\[[^\]]*\]", acotar, texto)
    cuerpo = re.sub(r"\([^()\n]*\)", "", cuerpo)  # indicaciones de actuación
    lineas = cuerpo.split("\n")
    if _G_ESCENA_LIBRETO.search(cuerpo):  # libreto de cine: solo se dice lo que va bajo el nombre de un personaje
        voz, hablantes, habla = [], set(), False
        for linea, original in zip(lineas, texto.split("\n")):
            s = linea.strip()
            nombre = _G_NOMBRE_SOLO.match(s) and not _G_ESCENA_LIBRETO.match(s) and s[-1] != "."
            if nombre:
                hablantes.add(s)
            voz.append(s if habla and s and not nombre else "")
            habla = bool(nombre) or (habla and bool(original.strip()))
        return {"voz": "\n".join(voz), "pantalla": pantalla, "pausas": pausas, "tramos": [], "planos": planos,
                "hablantes": sorted(hablantes), "formato": "libreto"}
    posibles = Counter(m.group(1) for m in (_G_PERSONAJE.match(x.strip().strip("*_> ")) for x in lineas) if m)
    voz, hablantes = [], set()
    columnas, en_acotacion, tabla = None, False, False
    for i, linea in enumerate(lineas, 1):
        s = linea.strip()
        if s.startswith("|") and s.count("|") >= 2:
            tabla = True
            celdas = [re.sub(r"<br\s*/?>", " ", c).strip().strip("*_").strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in celdas if c):
                voz.append("")
                continue
            if columnas is None:
                nombres = [plegar(c) for c in celdas]
                v = next((k for k, c in enumerate(nombres) if re.search(r"\bvoz\b|locuci|narraci|dialog|hablad|\baudio\b|a camara", c)), None)
                t = next((k for k, c in enumerate(nombres) if k != v and re.search(r"pantalla|\btexto|rotulo|super", c)), None)
                columnas = (v, t)
                voz.append("")
                continue
            v, t = columnas
            if t is not None and t < len(celdas) and re.search(r"\w", celdas[t]):
                pantalla.append((i, celdas[t].strip("\"“”«» ")))
            s = celdas[v] if v is not None and v < len(celdas) else ""
        else:
            columnas = None
        s = re.sub(r"\*\*|__|^>\s*|^[-*•]\s+", "", s).strip().strip("*_").strip()
        if not s:
            en_acotacion = False
            voz.append("")
            continue
        if s.startswith("#") or re.fullmatch(r"[-*_=\s]{3,}", s):
            voz.append("")
            continue
        s = _G_TIEMPO.sub("", s, count=1)
        pleg = plegar(s)
        p = _G_PANTALLA.match(pleg)
        if p and s[p.end():].strip():
            pantalla.append((i, s[p.end():].strip(" \"“”«»")))
        if _G_ACOTACION.match(pleg):
            en_acotacion = not s.split(":", 1)[1].strip()  # «IMAGEN:» sola: lo descrito viene debajo
            voz.append("")
            continue
        m = _G_VOZ.match(pleg)
        if m:
            s, en_acotacion = s[m.end():], False
        else:
            m = _G_PERSONAJE.match(s)
            if m and (m.group(1).isupper() or posibles[m.group(1)] >= 2):
                hablantes.add(m.group(1))
                s, en_acotacion = s[m.end():], False
        s = s.strip()
        if len(s) > 2 and s[0] in "\"“«" and s[-1] in "\"”»" and not re.search(r"[\"“”«»]", s[1:-1]):
            s = s[1:-1]  # la línea completa entre comillas es locución, no una cita
        voz.append("" if en_acotacion else s)
    return {"voz": "\n".join(voz), "pantalla": pantalla, "pausas": pausas, "planos": planos,
            "tramos": tramos, "hablantes": sorted(hablantes), "formato": "tabla" if tabla else "texto"}


def _cifra_redondeada(texto, problema, pauta):
    """«Casi trece millones» respalda 12.870.000; «más de trece millones» no."""
    pos = plegar(texto).find(plegar(problema["cifra"]))
    valores = [float(x) for x in _numeros(problema["cifra"])]
    originales = [float(x) for x in _numeros(pauta)]
    while pos >= 0:
        m = re.search(r"\b(casi|cerca de|unos|unas|alrededor de|mas o menos|mas de|sobre|pasad\w+)\s+(?:l[oa]s\s+)?\$?$", plegar(texto[max(0, pos - 30):pos]))
        if not m:
            return False
        modo = m.group(1)
        for v in valores:
            for o in originales:
                r = o / v if v else 0
                if (0.9 <= r < 1 if modo == "casi" else 1 < r <= 1.1 if modo in ("mas de", "sobre") or modo.startswith("pasad")
                        else 0.9 <= r <= 1.1):
                    return True
        pos = plegar(texto).find(plegar(problema["cifra"]), pos + 1)
    return False


def _y_medio(m):
    """«Seis millones y medio» → 6.500.000."""
    valores = _numeros(plegar(m.group(1)))
    if not valores:
        return m.group()
    unidad = 1000 if m.group(2).lower() == "mil" else 1000000
    return f"{int(max(float(x) for x in valores)) * unidad + unidad // 2:,}".replace(",", ".")


def _fidelidad_guion(voz, pauta):
    """Fidelidad de una historia real: admite redondeo oral y horas dichas, y cuida la etapa judicial."""
    extra = []
    for h, mm in re.findall(r"\b(\d{1,2}):(\d{2})\b", pauta):
        h, mm = int(h), int(mm)
        extra += [h % 12 or 12, (h + 1) % 12 or 12, mm, 60 - mm]
    voz = re.sub(r"\b(\d+|[a-záéíóú]+)\s+(millones|millón|mil)\s+y\s+medio\b", _y_medio, voz, flags=re.I)
    voz = re.sub(r"\b(\d+)\s+(?:millones|millón)\s+(\d+)\s+mil\b",  # «2 millones 100 mil» → 2.100.000
                 lambda m: f"{int(m.group(1)) * 1000000 + int(m.group(2)) * 1000:,}".replace(",", "."), voz)
    voz = re.sub(r"\b\d+(?:[.,]\d+)*\s+(?:mil millones|millones|millón|mil)\b",  # «640 mil» → 640.000
                 lambda m: f"{max(float(x) for x in _numeros(plegar(m.group()))):,.0f}".replace(",", "."), voz)
    problemas = [p for p in revisar_fidelidad(voz, pauta + "\n" + " ".join(map(str, extra)), "reportaje")
                 if p["tipo"] != "cifra_no_en_pauta" or not _cifra_redondeada(voz, p, pauta)]
    if _G_CAUSA.search(plegar(pauta)) and not _G_CAUSA_DICHA.search(plegar(voz)):
        problemas.append({"tipo": "etapa_judicial_omitida", "categoria": "fidelidad", "penalizacion": 8.0,
                          "fragmento": "el material habla de una causa y la voz no dice en qué etapa está",
                          "consejo": "Di si hay investigación, formalización, acusación o sentencia. Sin eso la historia insinúa un culpable."})
    return problemas


def _revisar_escenario_guion(voz, guion, pauta, segundos, ppm):
    problemas, bloqueantes = [], []
    oraciones = [o for linea in voz.split("\n") if linea.strip() for o in dividir_oraciones(linea)]
    habladas = palabras_habladas(voz)
    duracion = habladas * 60.0 / ppm + guion["pausas"]
    meta = {"segundos": round(duracion, 1), "segundos_objetivo": segundos, "ppm": ppm, "palabras_habladas": habladas,
            "pausas": guion["pausas"], "formato": guion["formato"], "hablantes": guion["hablantes"],
            "textos_en_pantalla": len(guion["pantalla"]), "planos": guion["planos"], "cumple_duracion": None,
            "voz": re.sub(r"\n{3,}", "\n\n", voz).strip()}

    def anotar(tipo, peso, consejo, fragmento, ini=None, linea=None):
        problemas.append({"tipo": tipo, "categoria": "guion", "penalizacion": peso, "consejo": consejo, "fragmento": fragmento,
                          "linea": linea if linea is not None else (_linea_de(voz, ini) if ini is not None else None)})

    if not habladas:
        bloqueantes.append(_bloqueante("guion_sin_voz", "No encontré texto hablado. Escribe la voz fuera de corchetes o en una columna «Voz»."))
        return problemas, bloqueantes, meta
    marcado = sum(d for _, d in guion["tramos"])
    if segundos and (guion["formato"] == "libreto" or len(guion["hablantes"]) >= 2):
        # Escena actuada: la acción muda también dura. Si hay tiempos marcados, mandan; si no, solo se sabe si el diálogo se pasa.
        meta["cumple_duracion"] = 0.85 * segundos <= marcado <= 1.05 * segundos if marcado else None
        if duracion > 1.05 * segundos:
            meta["cumple_duracion"] = False
            bloqueantes.append(_bloqueante("guion_excede_duracion", f"Solo el diálogo dura unos {duracion:.0f} s y pidieron {segundos} s."))
    elif segundos:
        meta["cumple_duracion"] = 0.65 * segundos <= duracion <= 1.05 * segundos
        sobran = int(round((duracion - segundos) * ppm / 60.0))
        if duracion > 1.10 * segundos:
            bloqueantes.append(_bloqueante("guion_excede_duracion",
                f"Dura unos {duracion:.0f} s y pidieron {segundos} s. Corta unas {sobran} palabras: saca una escena o un dato, no aceleres la lectura."))
        elif duracion > 1.05 * segundos:
            anotar("guion_casi_largo", 3.0, f"Sobran unas {sobran} palabras.", f"{duracion:.0f} s de {segundos} s")
        elif duracion < 0.65 * segundos:
            anotar("guion_corto", 3.0, "Suma una acción con consecuencias o ajusta el tiempo ofrecido. No rellenes ni estires frases.",
                   f"{duracion:.0f} s de {segundos} s")
    if guion["planos"] > 10 * (segundos or max(duracion, marcado)) / 60.0 and guion["planos"] > 5:
        anotar("guion_muchos_planos", 3.0, "Demasiadas tomas para el tiempo. Deja de 5 a 7 por minuto, cada una con una acción.", f"{guion['planos']} imágenes")
    primera = oraciones[0]
    if palabras_habladas(primera) > 22:
        anotar("guion_arranque_largo", 3.0, "La primera frase debe entenderse de un golpe. Deja una acción y pasa el contexto a la siguiente.",
               primera[:80], voz.find(primera[:20]))
    lineas = voz.split("\n")
    apretados = []
    for k, (ln, declarado) in enumerate(guion["tramos"]):
        hasta = guion["tramos"][k + 1][0] - 1 if k + 1 < len(guion["tramos"]) else len(lineas)
        real = palabras_habladas("\n".join(lineas[ln - 1:hasta])) * 60.0 / ppm
        if real > declarado * 1.2 + 1:
            apretados.append((ln, declarado, real))
    if apretados:
        anotar("guion_tiempo_no_calza", 2.0, "La voz no cabe en el tiempo marcado. Recalcula a 2,5 palabras por segundo.",
               ", ".join(f"L{ln}: {real:.0f} s en {dec} s" for ln, dec, real in apretados[:4]), linea=apretados[0][0])
    largas = [o for o in oraciones if palabras_habladas(o) > 28]
    for o in largas[:4]:
        anotar("guion_frase_sin_aire", 2.0, f"{palabras_habladas(o)} palabras de corrido. Pártela donde respirarías al leerla.", o[:80], voz.find(o[:20]))
    racha = peor = rafagas = 0
    for o in oraciones if len(guion["hablantes"]) < 2 else []:
        racha = racha + 1 if palabras_habladas(o) <= 4 else 0
        rafagas += racha == 3
        peor = max(peor, racha)
    if peor >= 4 or rafagas >= 2:
        anotar("guion_rafaga", 4.0, "Fragmentos en ráfaga. Une dos o tres en una frase con verbo.", f"{peor} frases seguidas de 4 palabras o menos")
    revisado = [(None, plegar(voz))] + [(ln, plegar(t)) for ln, t in guion["pantalla"]]
    for ln, pleg in revisado:
        for rx, consejo in _G_MOLDES:
            for m in rx.finditer(pleg.lstrip() if rx is _G_MOLDES[0][0] else pleg):
                anotar("guion_molde", 4.0, consejo, m.group().strip(), None if ln else m.start(), ln)
        m = _G_CTA.search(pleg)
        if m and not (pauta and _G_PIDE_CTA.search(plegar(pauta))):
            anotar("guion_cta_no_pedido", 3.0, "Nadie pidió llamado a la acción. Termina en la historia.", m.group(), None if ln else m.start(), ln)
    m = _G_MORALEJA.search(plegar(enmascarar_citas(" ".join(oraciones[-2:]))))
    if m:
        anotar("guion_moraleja", 5.0, "El final explica la lección. Corta en la última acción, imagen o cita.", m.group(), voz.rfind(oraciones[-1][:20]))
    signos = list(_G_SIGNO.finditer(voz))
    if signos:
        anotar("guion_cifra_escrita", min(4.5, 1.5 * len(signos)), "Escribe la voz como se dice: «por ciento», «pesos», «kilómetros», «casi trece millones».",
               ", ".join(sorted({x.group() for x in signos}))[:80], signos[0].start())
    for ln, t in guion["pantalla"]:
        if contar_palabras(t) > 10:
            anotar("guion_texto_en_pantalla_largo", 1.5, "Nadie alcanza a leerlo mientras escucha. Déjalo en 8 palabras o menos.", t[:80], linea=ln)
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
_MEDIDA_DATOS = re.compile(
    r"(?<![\d:.,])(\d+(?:[.,]\d+)*)\s*(?:(?:por cada |el |la ))?"
    r"(%|por ciento|[a-zñ]+(?:\s+(?:por (?:hora|segundo|minuto|dia)|cuadrados|lineales|cubicos))?)")
_ACTOR_DATOS = re.compile(
    r"\b(?:junta|direccion|universidad|municipalidad|municipio|sindicato|naviera|club|liceo|alcalde\w*|"
    r"director\w*|consultora|asociacion|trabajadores|escolares|cooperativa|mercado|archivo|familia|"
    r"editor\w*|niet[ao]|empresa|organizacion|concejo|consejo|comision|ministerio|gobierno|fiscalia|"
    r"tribunal|instituto|fundacion|servicio|banco|hospital|contraloria|seremi|policia)\b")


def _anclas_datos(frase):
    return {w[:6] if w.isalpha() else w for w in re.findall(r"\d+(?:[.,:]\d+)*|[a-zñ]{4,}", frase)
            if w not in {"para", "desde", "esta", "este", "segun", "como", "entre", "durante", "sobre", "hasta"}}


# Una fecha válida para un hito puede ser falsa para otro.
_HITOS = [
    r"public(?:o|aron|ad[ao]s?|ara|acion|an|ar)|difund\w*|anunci\w*",
    r"promulg\w*",
    r"vigor|vigencia|cambio|regir\w*|rige\w*",
    r"levant\w*|recog\w*|capt\w*|tomo|toma|tomaron|midio|medicion",
    r"comenz\w*|empez\w*|abrio|abrieron|inici\w*|desde|comienza|apertura",
    r"cobr(?:ar|o|aron)|pagar(?:on)?|pago|pagos",
    r"estren\w*|debut\w*",
    r"jug(?:o|aron)|disput(?:o|aron)|celebr(?:o|aron)",
    r"termin(?:o|aron|ara|aran|a|an|ado|ada)|cerro|cierre|finaliz\w*|hasta|vence\w*|vencio|vencimiento",
    r"disponible|consult\w*|acced\w*",
    r"reabr\w*|volvio|volver|reapertura",
    r"present\w*", r"ingres(?:o|aron|ad[ao]s?)",
    r"aprob\w*|vot\w*",
    r"realiz\w*|efectu\w*|hicieron|hizo",
]
_HITOS = [re.compile(r"\b(?:" + x + r")\b") for x in _HITOS]
_TRAMO_MES = re.compile(r"\b(inicios|principios|comienzos|fines|finales|mediados) de ([a-z]+)\b")


def _misma_fecha(x, y):
    # Una fecha resumida puede omitir día o año.
    if x == y:
        return True
    # Distinguir también «5 de mayo de 2024» de «15 de mayo de 2024».
    return (f" de {x} de " in f" de {y} de " or f" de {y} de " in f" de {x} de ")


def _origen_plazo(frase):
    m = re.search(r"\b(\d+ (?:dias?|meses|años?)) (?:despues de|desde|tras|a partir de) "
                  r"(?:(?:la|su|haberse|ser) )?(public|promulg|firm|notific|aprob)\w*", frase)
    return m.groups() if m else None


def _hitos_fechados(frase):
    for parte in re.split(r"[,;]|\s+(?:y|pero|mientras que|aunque)\s+", frase):
        # Un comienzo genérico no debe competir con el inicio del cobro.
        if re.search(r"\b(?:pagar|cobrar|cobro)\b", parte):
            parte = re.sub(r"\b(?:comenz|empez|inici)\w*\b", "", parte)
        fechas = set(_FECHA_DATOS.findall(parte))
        if len(fechas) != 1:
            continue
        for i, rx in enumerate(_HITOS):
            if rx.search(parte):
                yield i, next(iter(fechas))


def _cruce_fecha(originales, frase):
    """Busca fechas intercambiadas aun cuando todas las cifras estén en la fuente."""
    if not _FECHA_DATOS.search(frase):
        return None
    por_hito = {}
    for i, fuente in enumerate(originales):
        for hito, fecha in _hitos_fechados(fuente):
            por_hito.setdefault(hito, []).append((i, fecha))
    for hito, fecha in _hitos_fechados(frase):
        candidatos = por_hito.get(hito)
        if candidatos and not any(_misma_fecha(fecha, f) for _, f in candidatos):
            return candidatos[0][0]
    return None


def _cambio_fecha(a, b):
    def tramos(frase):
        for tramo, mes in _TRAMO_MES.findall(frase):
            if _FECHA_DATOS.fullmatch(mes):
                yield mes, (0 if tramo in {"inicios", "principios", "comienzos"}
                            else 1 if tramo == "mediados" else 2)
    inicial = dict(tramos(a))
    if any(mes in inicial and inicial[mes] != tramo for mes, tramo in tramos(b)):
        return True
    fechas, nuevas = set(_FECHA_DATOS.findall(a)), set(_FECHA_DATOS.findall(b))
    if fechas and nuevas and not any(_misma_fecha(x, y) for x in fechas for y in nuevas):
        return True
    return len(fechas) > 1 and _cruce_fecha([a], b) is not None


_FRECUENCIA = re.compile(
    r"\b(?:(?:por|al|a la|cada) (dia|semana|mes|año|hora|segundo|minuto)|"
    r"(diari[oa]s?|semanal(?:es)?|mensual(?:es)?|anual(?:es)?))\b")
_PERIODO = {"dia": "dia", "sem": "semana", "men": "mes", "anu": "año"}


def _periodo(texto):
    m = _FRECUENCIA.search(texto)
    if m:
        return m[1] or _PERIODO[m[2][:3]]
    return None


_DENOMINADORES = {"s": "segundo", "seg": "segundo", "min": "minuto", "h": "hora",
                  "hr": "hora", "dia": "dia", "mes": "mes", "semana": "semana", "año": "año"}
_TASA_ABREVIADA = re.compile(
    r"(?<=\d)(\s*(?:k?m[23²³]?|kg|g|l|lt|lts|ml))\s*/\s*("
    + "|".join(_DENOMINADORES) + r")\b")


def _medidas(frase):
    ignorar = {"y", "o", "a", "en", "de", "del", "que", "por", "para", "con", "al", "no", "se", "son",
               "eran", "sin", "llevan", "tienen", "estan", "fueron", "quedan", "segun", "entre", "como"}
    frase = re.sub(r"\bunidad(?:es)? de fomento\b", "uf", frase)
    frase = re.sub(r"\bunidad(?:es)? tributarias? mensual(?:es)?\b", "utm", frase)
    # Expandir primero la tasa para conservar el denominador de «m³/s».
    frase = _TASA_ABREVIADA.sub(lambda m: m[1] + " por " + _DENOMINADORES[m[2]], frase)
    frase = re.sub(r"(?<=\d)(\s*k?m)([23²³])\b",
                   lambda m: m[1] + (" cuadrados" if m[2] in "2²" else " cubicos"), frase)
    for m in _MEDIDA_DATOS.finditer(frase):
        n, u = m.groups()
        if u in ignorar or u.endswith(("aron", "ieron", "aban", "ian")) or _FECHA_DATOS.fullmatch(n):
            continue
        u = _FRECUENCIA.sub("", u).strip().replace("por ciento", "%")
        base, espacio, dimension = u.partition(" ")
        base = {"kilogramos": "kilos", "kg": "kilos", "km": "kilometros",
                "mts": "metros", "m": "metros", "ha": "hectareas", "g": "gramos", "ml": "mililitros",
                "l": "litros", "lt": "litros", "lts": "litros"}.get(base, base)
        # La frecuencia puede seguir al complemento, p. ej. toneladas de residuos al día.
        ventana = re.split(r"[,.;:\d]|\b(?:y|pero)\b", frase[m.start(2):m.end(2)+42])[0]
        yield n, base + espacio + dimension, _periodo(ventana)


_PLAZOS = re.compile(
    r"\b(\d+|un[ao]?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce) "
    r"(dias?|horas?) (habiles?|habil|corrid[ao]s?|naturales?|natural|calendario|pedagogicas?|cronologicas?)\b")


def _plazos(frase):
    for n, unidad, tipo in _PLAZOS.findall(frase):
        if not n.isdigit():
            n = str(_parsear_bloque_num([n]))
        clase = "corrido" if tipo.startswith(("corrid", "natural", "calendario")) else tipo[:4]
        yield (n, unidad.rstrip("s")), clase


def _cambio_unidad(a, b):
    plazos = dict(_plazos(a))
    if any(k in plazos and plazos[k] != v for k, v in _plazos(b)):
        return True
    medidas = {}
    for n, u, periodo in _medidas(a):
        if u:
            medidas.setdefault(n, set()).add((u, periodo))
    for n, u, periodo in _medidas(b):
        if u and n in medidas and not any(
            v == u
            and (not p or not periodo or p == periodo) for v, p in medidas[n]
        ):
            return True
    return False


# ---------------------------------------------------------------------------
# Alcance, polaridad, causa, ausencia y estado entre dos oraciones alineadas
# ---------------------------------------------------------------------------
# Complementa _cambio_local, que cuenta marcas en la oración completa. Aquí cada
# marca se lee en su construcción (qué verbo se niega, sobre qué base se calcula
# una proporción, qué operador gobierna un infinitivo). Entrada ya plegada.
# Ante la duda se calla: exige un vínculo léxico y descarta complementos («7 de
# 30» frente a «las otras 23»).


def _alc_rx(patron):
    return re.compile(r"\b(?:" + patron + r")\b")


_ALC_VACIAS = frozenset(
    "para desde hasta segun como entre durante sobre este esta estos estas esos esas ellos ellas cada todo toda todos "
    "todas tambien ademas donde cuando mas menos muy bien tras ante contra pero aunque porque sino quien quienes cual "
    "presencia existencia parte caso casos haber sido fueron habia habian tiene tienen era eran esta estan ayer".split())
_ALC_CORTE = re.compile(r"[,;:.()«»\"“”?¿]|\b(?:pero|aunque|mientras|sino|porque|y|e|ademas)\b")
_ALC_DET = re.compile(r"\b(?:el|un|una|la|los|las|del|al|su|sus|este|esta|ese|esa|cada|de|segun|con|en|por|como)\s+$")
_ALC_AUX = (r"(?:(?:se|lo|la|le|los|las|les|me|nos|ha|han|habia|habian|haya|hayan|fue|fueron|es|son|era|eran|esta|estan|"
            r"sido|haber|haberse|podido|pudo|pudieron|logro|lograron|aun|todavia)\s+){0,4}")
_ALC_NEGADO = re.compile(
    r"\b(?:(?:no|nunca|jamas|tampoco|ni|sin)\s+" + _ALC_AUX + r"|(?<!no )(?:dejo|dejaron|ceso|cesaron|carec\w+) de\s+|evit\w+\s+)$")
_ALC_NADIE = _alc_rx(r"ningun\w*|nadie|nunca|jamas|tampoco")
_ALC_RESTO = _alc_rx(r"rest[oa]\w*|demas|otr[oa]s?|en cambio")
_ALC_CONTRASTE = _alc_rx(r"pero|aunque|mientras|salvo|excepto|sino")
_ALC_SI_AFIRMA = re.compile(r"\b(?:pero|aunque|y|mientras que)(?: \w+)? si\b|\bsino\b|\d si\b")
_ALC_CONDICION = _alc_rx(r"solo|unicamente|si|sin|salvo|excepto|a menos|hasta|mientras|siempre que")
_ALC_DUDA = _alc_rx(
    r"podri\w+|habri(?:a|an)|seri(?:a|an)|deberi(?:a|an)|tendri(?:a|an)|pued[ae]n?|posib\w+|probabl\w+|eventual\w*|quizas?|"
    r"tal vez|hipotesis|sug(?:er|ier|ir)\w+|presunt\w+|supuest\w+|aparent\w+|(?:investig|estudi|evalu|analiz)(?:a|an|ar|ara|aran|ando)|"
    r"descart\w+|nieg\w+|nego")


def _alc_raiz(palabra):
    return palabra.rstrip("s")[:6]


def _alc_raices(texto):
    return [_alc_raiz(w) for w in re.findall(r"[a-zñ]{4,}", texto) if w not in _ALC_VACIAS]


def _alc_mismo(v, w):
    """Dos formas de un verbo comparten al menos el 70 % de la más corta."""
    v, w = (re.sub(r"ducir", "dujir", x) for x in (v, w))
    n = 0
    while n < min(len(v), len(w)) and v[n] == w[n]:
        n += 1
    return n >= max(4, -(-7 * min(len(v), len(w)) // 10))


def _alc_cifras(texto):
    return set(re.findall(r"\d+(?:[.,:]\d+)*", texto)) | {n for n, *_ in _numeros_en_palabras(texto)} | set(
        _FECHA_DATOS.findall(texto)) | set(re.findall(r"\b(?:sabado|domingo|feriado)s\b", texto))


# --- Polaridad: predicado negado en una oración y afirmado en la otra --------

_ALC_PRET = r"(?:o|a|an|aron|ar|ad[oa]s?)"
# (afirma, niega, exige objeto). Un sinónimo no cambia el signo, la negación sí.
_ALC_PREDICADOS = [
    (rf"encontr\w+|encuentran?|hall{_ALC_PRET}|detect{_ALC_PRET}|identific{_ALC_PRET}|registr{_ALC_PRET}|"
     rf"observ{_ALC_PRET}|advirti\w+|constat{_ALC_PRET}", r"descart\w+", True),
    (r"inclu[iy]\w*|contempl\w+|consider\w+|abarc\w+|comprend\w+|cubr\w+", r"exclu[iy]\w*|omit\w+|descart\w+", True),
    (r"pued[ae]n?|permit\w+|autoriz\w+|habilit\w+|admit\w+", r"impid\w+|impedir\w*|prohib\w+|imposibilit\w+", True),
    (r"aprob\w+|acog\w+|acept\w+|ratific\w+|respald(?:o|a|an|aron)|aval(?:o|a|an|aron)",
     r"rechaz\w+|den(?:eg|ieg)\w+|desestim\w+|vet(?:o|aron)", True),
    (r"obligatori\w+|exigibles?", r"voluntari\w+|optativ\w+|opcional\w*|facultativ\w+", False),
] + [(raiz + r"\w*", rf"(?:in|im|i|des|dis){raiz}\w*", False) for raiz in (
    "cumpl complet correct valid suficien legal proceden compatib constitucional viabl admisib justific necesari "
    "autoriz conform favorabl actualiz abastec proteg adecuad oportun eficien habitab accesib disponib").split()]
_ALC_PREDICADOS = [(_alc_rx(p), _alc_rx(n), o) for p, n, o in _ALC_PREDICADOS]


def _alc_lecturas(frase, rx, signo):
    """Cada mención del predicado con su signo neto, su cláusula y su complemento."""
    for m in rx.finditer(frase):
        antes, despues = frase[:m.start()], frase[m.end():]
        negado = bool(_ALC_NEGADO.search(antes))
        if _ALC_DET.search(antes) and not negado and re.search(r"[oa]s?$", m.group()):
            continue  # «el registro», «la prohibida»: nombre o adjetivo, no predicado
        corte = _ALC_CORTE.search(despues)
        derecha = despues[:corte.start()] if corte else despues
        izquierda = antes[max([c.end() for c in _ALC_CORTE.finditer(antes)] or [0]):]
        yield signo != (negado or bool(_ALC_NADIE.search(izquierda))), izquierda + m.group() + derecha, _alc_raices(derecha)[:3]


def _alc_comparables(a, b, tramo):
    """Descarta el complemento: «las otras 68», «pero sí en el sur» o una cifra que la fuente no trae."""
    return not _ALC_SI_AFIRMA.search(a + " | " + b) and (
        bool(_ALC_RESTO.search(a)) == bool(_ALC_RESTO.search(b))) and not _alc_cifras(tramo) - _alc_cifras(a)


def _alc_opuestas(a, b, la, lb, objeto, condicion=False):
    if not la or not lb or len({s for s, *_ in la}) > 1 or len({s for s, *_ in lb}) > 1 or la[0][0] == lb[0][0]:
        return False
    ra, rb = set(_alc_raices(a)), set(_alc_raices(b))
    for _, ca, oa in la:
        for _, cb, ob in lb:
            na, nb = _alc_cifras(ca), _alc_cifras(cb)
            if na != nb and (na and nb or _ALC_CONTRASTE.search(a + " " + b)) or not _alc_comparables(a, b, cb):
                continue
            if condicion and (_ALC_CONDICION.search(ca) or _ALC_CONDICION.search(cb)):
                continue
            if not objeto:
                if len(set(_alc_raices(ca)) & set(_alc_raices(cb))) >= 1:
                    return True
            elif set(oa) & rb and set(ob) & ra and not (set(oa) - rb and set(ob) - ra):
                return True
    return False


def _alc_polaridad(a, b):
    # En una prohibición de exigir algo, el verbo subordinado no afirma
    # que el trámite sea obligatorio. El permiso debe conservar su signo.
    pares = (
        (r"prohib\w+ que", r"(?<!no )podra(?:n)? (?:exigir|pedir|requerir)"),
        (r"exig\w+|oblig\w+", r"no (?:debera[n]?|tendra[n]? que|sera necesario)"),
        (r"descarto (?:la )?(?:presencia|existencia)", r"(?<!no )(?:detecto|encontro|hallo)"),
        (r"mantuvo|manten\w*|intact[oa]s?", r"(?<!no )(?:modific|alter|cambi)(?:o|ara|aron)"),
    )
    if len(_anclas_datos(a) & _anclas_datos(b)) >= 3 and not re.search(r"\b(?:no|pero|salvo|excepto)\b", a):
        if any(_alc_rx(x).search(a) and _alc_rx(y).search(b) for x, y in pares):
            return True
    for i, (pos, neg, objeto) in enumerate(_ALC_PREDICADOS):
        la, lb = (list(_alc_lecturas(f, pos, True)) + list(_alc_lecturas(f, neg, False)) for f in (a, b))
        if _alc_opuestas(a, b, la, lb, objeto, condicion=i == 2):
            return True
    # El mismo verbo, fuera de las clases anteriores: «no entregó» y «entregó».
    for x, y in ((a, b), (b, a)):
        for m in re.finditer(r"\b(?:no|nunca|jamas|tampoco|nadie|(sin))\s+" + _ALC_AUX + r"([a-zñ]{4,})", x):
            if m.group(2) in _ALC_VACIAS or m.group(2).endswith("mente"):
                continue
            if not m.group(1) and len(m.group(2)) < 5:
                continue
            rx = re.compile(r"\b" + _alc_raiz(m.group(2))[:5] + r"(?!\w*(?:cion|miento)\b)\w*")
            if m.group(1):  # «sin respaldo» solo se opone a «con respaldo», no a cualquier mención
                con, sin = (re.compile(rf"\b{p} (?:l[ao]s? |sus? )?{rx.pattern[2:]}") for p in ("con", "sin"))
                if con.search(y) and not sin.search(y) and not con.search(x) and _alc_comparables(a, b, b):
                    return True
                continue
            if _alc_opuestas(a, b, list(_alc_lecturas(a, rx, True)), list(_alc_lecturas(b, rx, True)), True,
                             condicion=True):
                return True
    return False


# --- Causa: asociación, secuencia o causa negada convertidas en causa --------

_ALC_HACIA = re.compile(  # causa → efecto
    r"(?<!se )\b(?:(?:provoc|caus|gener|origin|desat|ocasion)(?:o|aron|a|an)|produj(?:o|eron)|"
    r"(?:llev|oblig)(?:o|aron) a|(?:hizo|hicieron|permitio) (?:que|subir|bajar|crecer|caer|aumentar|reducir|disminuir|mejorar))\b")
_ALC_DESDE = _alc_rx(  # efecto ← causa
    r"(?:provocad|causad|generad|producid|originad|motivad|ocasionad)[oa]s? por|se (?:deb(?:e|en|io|ieron|ia)|atribuy\w+) al?|"
    r"se explic(?:a|an|o|aron) por|debido al?|gracias al?|a raiz del?|a causa del?|por culpa del?|por efecto del?|producto del?|"
    r"(?:como )?(?:consecuencia|resultado) del?|(?:respond|obedec)(?:e|en|io|ieron|ia) al?")
_ALC_ASOCIA = _alc_rx(
    r"coincid\w+|asociad[oa]s?|asocian?|asociacion (?:entre|con)|correlacion\w*|vincul\w+|relacion\w* (?:con|entre)|"
    r"al mismo tiempo|en l[oa]s? mism[oa]s? \w+ que|en paralelo|simultane\w+|a la par|tras|(?:despues|luego) del?|desde que")
_ALC_EXPLICA = _alc_rx(
    r"por|porque|ya que|dado que|debid\w+|culp\w+|responsab\w+|explic\w+|motiv\w+|razon\w*|efecto\w*|consecuencia\w*|impact\w+")
_ALC_NO_PRUEBA = re.compile(
    r"\b(?:no|sin|tampoco|ni)\s+(?:\w+\s+){0,3}?(?:atribui\w*|prueban?|demuestran?|demostr\w+|signific\w+|implican?|"
    r"acreditan?|establec\w+|concluir|afirmar|evidencia)\b")
_ALC_CONCAUSA = _alc_rx(
    r"un[oa] de l[oa]s (?:factores|motivos|causas|razones)|entre (?:las causas|los factores|otr[oa]s)|contribuy\w+|influy\w+|"
    r"incidi\w+|en parte|parcialmente")
_ALC_CAUSA_UNICA = _alc_rx(r"unic[oa] (?:causa|factor|motivo|razon|responsable)|exclusivamente|unicamente|por completo|enteramente")


def _alc_causas(frase):
    """Relaciones causales afirmadas: (raíces de la causa, raíces del efecto)."""
    if "¿" in frase or _ALC_DUDA.search(frase):
        return
    for rx in (_ALC_HACIA, _ALC_DESDE):
        for m in rx.finditer(frase):
            antes, despues = frase[:m.start()], frase[m.end():]
            if _ALC_NEGADO.search(antes) or rx is _ALC_HACIA and _ALC_DET.search(antes):
                continue
            inicio = rx is _ALC_DESDE and len(antes.split()) <= 1
            if inicio:
                antes, despues = despues.split(",", 1)[::-1] if "," in despues else (antes, despues)
            else:
                despues = re.split(r"[,;]", despues)[0]
            izquierda, derecha = set(_alc_raices(antes)), set(_alc_raices(despues))
            yield (izquierda, derecha) if rx is _ALC_HACIA else (derecha, izquierda)


def _alc_causa(a, b):
    if _ALC_CONCAUSA.search(a) and _ALC_CAUSA_UNICA.search(b) and not _ALC_CONCAUSA.search(b):
        return True
    nuevas = list(_alc_causas(b))
    if not nuevas:
        return False
    # «No se explica por X» frente a «se debe a Y y también a X».
    for m in _ALC_DESDE.finditer(a):
        if _ALC_NEGADO.search(a[:m.start()]) or re.search(r"\bno $", a[:m.start()]):
            negada = set(_alc_raices(re.split(r"[,;]|\bsino\b", a[m.end():])[0]))
            enlace = _ALC_DESDE.search(b)
            afirmada = set()
            for tramo in re.split(r"[,;]|\b(?:y|e|sino)\b", b[enlace.end():] if enlace else ""):
                if not re.search(r"\b(?:no|ni|sin)\b", tramo):
                    afirmada.update(_alc_raices(tramo))
            if negada and 2 * len(negada & afirmada) > len(negada):
                return True
    previas, raices = list(_alc_causas(a)), set(_alc_raices(a))
    ancladas = [(c, e) for c, e in nuevas if c & raices and e & raices]
    if _ALC_NO_PRUEBA.search(a) and "sino" not in a and not previas and ancladas and not _ALC_NO_PRUEBA.search(b):
        return True
    if _ALC_ASOCIA.search(a) and not previas and ancladas and not _ALC_ASOCIA.search(b) and not _ALC_EXPLICA.search(a):
        return True
    # Causa y efecto intercambiados.
    return any(c & e2 and e & c2 and not c & c2 and not e & e2 for c, e in previas for c2, e2 in nuevas)


# --- Ausencia: falta de datos convertida en ausencia del hecho ---------------

_ALC_DATO = r"(?:datos?|registros?|informacion|antecedentes|evidencias?|pruebas?|indicios|certeza|cifras|constancia|respuesta)"
_ALC_SABER = r"(?:saber|determinar|confirmar|establecer|verificar|conocer|comprobar|concluir|precisar|acreditar)"
_ALC_IGNORA = _alc_rx(
    rf"(?:no|tampoco) (?:se )?(?:consta\w*|sabe|conoce|informa\w*|informo|especific\w+|detall\w+|precis\w+|respondi\w+|midi\w+|"
    rf"figura\w*|aparec\w+|report\w+|(?:ha )?(?:pudo|podido|pudieron|puede|es posible|fue posible|permit\w+) {_ALC_SABER}|"
    rf"(?:hay|habia|exist\w+|encontr\w+|hall\w+|tiene\w*|tenia\w*|cuentan? con|dispone\w* de|conserv\w+|guard\w+|entrego|entregaron) {_ALC_DATO})|"
    rf"se (?:desconoc\w+|ignora)|desconoc\w+|sin (?:que conste|{_ALC_DATO})|falta\w* {_ALC_DATO}|imposible {_ALC_SABER}|"
    r"por (?:determinar|confirmar|verificar)|omit\w+|omision\w*")
_ALC_INEXISTE = (r"no (?:hubo|hay|exist\w+|ocurri\w+|recibi\w+|tuvo|tuvieron|present\w+|realiz\w+|(?:se )?(?:produj\w+|registr\w+))|"
                 r"inexisten\w*|nunca|jamas|cero|descart\w+")
_ALC_NIEGA_HECHO = _alc_rx(_ALC_INEXISTE + r"|nadie|ningun\w*")
_ALC_INEXISTE = _alc_rx(_ALC_INEXISTE)
_ALC_INCOGNITA = re.compile(  # verbo principal de «si/que (el sujeto) llegó»
    r"^(?:\s+\w+){0,3}?\s+(?:si|que)\s+(?:(?:el|la|los|las|su|sus|un|una|ese|esa)\s+\w+(?:\s+del?\s+(?:l[ao]s?\s+)?\w+)*\s+)?"
    + _ALC_AUX + r"([a-zñ]{4,}(?:o|on|ia|ian|ra|ran|ad[oa]s?|id[oa]s?))\b")


def _alc_ausencia(a, b):
    if _ALC_IGNORA.search(b) or "¿" in b:
        return False
    marcas = list(_ALC_IGNORA.finditer(a))
    if marcas and _ALC_NIEGA_HECHO.search(b) and not _ALC_INEXISTE.search(_ALC_IGNORA.sub(" ", a)):
        return True
    if _ALC_DUDA.search(b) or re.search(r"\bsi\b", b):
        return False
    for marca in marcas:
        m = _ALC_INCOGNITA.search(a[marca.end():])
        if m and not any(_alc_mismo(m.group(1), w) for w in re.findall(r"[a-zñ]{4,}", a[:marca.start()])) and any(
                _alc_mismo(m.group(1), n.group()) and not _ALC_DET.search(b[:n.start()])
                for n in re.finditer(r"[a-zñ]{4,}", b)):
            return True
    return False


# --- Estado: etapa posterior a la documentada u operador modal perdido -------

_ALC_HECHO = r"(?:o|aron|ad[oa]s?)"
_ALC_OBRA = r"(?:obras?|faenas?|trabajos?|construccion)"
_ALC_ETAPAS = [[_alc_rx(x) for x in escala] for escala in [
    [r"preseleccion\w*|preliminar|en evaluacion|provisori[oa]s?",
     r"confirmad[oa]s?|ratificad[oa]s?|definitiv[oa]s?"],
    [r"autoriz(?:o|aron|ad[ao]s?)|aprob(?:o|aron|ad[ao]s?)",
     r"efectu(?:o|aron|ad[ao]s?)|concret(?:o|aron|ad[ao]s?)|desembols(?:o|aron|ad[ao]s?)"],
    [r"invit(?:o|aron|acion)|ofrecio|oferta en estudio", r"acept(?:o|aron|ad[ao]s?)"],
    [r"(?:empezo|comenzo|empezaron|comenzaron) a \w+r", r"(?:termino|terminaron|acabo|acabaron) de \w+r"],
    [r"formul\w+ (?:de )?cargos|investig\w+|indag\w+|denunci\w+|acus(?:o|a|an|aron|acion\w*)|imput\w+|formaliz\w+|querell\w+|"
     r"sumarios?|demand(?:o|aron)",
     rf"(?:sancion|mult|conden|sentenci|inhabilit){_ALC_HECHO}|destituy(?:o|eron)|destituid[oa]s?|culpables?"],
    [r"borrador|anteproyecto|consulta (?:ciudadana|publica)|en (?:tramite|tramitacion|discusion)|proyecto de ley|mocion|indicacion\w*",
     rf"promulg{_ALC_HECHO}|entr(?:o|aron) en (?:vigor|vigencia)|(?:ya|esta|estan) (?:rigen?|vigentes?)|rigen? desde|es ley|"
     r"(?:convirtio|convertid[oa]) en ley"],
    [r"comision\b[^.;]*?\b(?:aprob|despach)\w+|(?:aprob|despach)\w+[^.;]*?\bcomision",
     r"(?:aprob|despach|ratific)\w+(?:(?!pendient|falt|vot|deb|aun|todavia|rest|qued|pas[oae]|\bno\b)[^.;])*?\b(?:sala|pleno)|"
     r"(?:camara|senado|congreso|sala|pleno) (?:ya )?(?:aprobo|despacho|ratifico)|aprobad[oa]s? (?:por|en) (?:la camara|el senado|el congreso)"],
    [r"licitacion|licit(?:o|a|ara)|llam\w+ a concurso|(?:recib|recep)\w+ (?:de )?ofertas", rf"adjudic{_ALC_HECHO}",
     r"(?:firm|suscrib)(?:o|io|aron|ieron) (?:el|un|los) (?:contrato|convenio|acuerdo)|contrato (?:ya )?(?:fue |quedo )?(?:firmado|suscrito)"],
    [r"(?:etapa|fase) de (?:diseño|ingenieria|estudio|evaluacion)|diseño|(?:pre)?factibilidad",
     rf"en (?:construccion|ejecucion|obras)|(?:comenz|empez|inici|part|avanz)\w+[^,.;]{{0,30}}\b{_ALC_OBRA}|"
     rf"{_ALC_OBRA}[^,.;]{{0,30}}\b(?:comenz|empez|inici|part|avanz)\w+|avance",
     rf"inaugur{_ALC_HECHO}|entr(?:o|aron) en (?:operacion|servicio|funcionamiento)|(?:ya|esta|estan) (?:operan?|funcionan?|operativ[oa]s?)|"
     rf"(?:termin|finaliz|complet){_ALC_HECHO}[^,.;]{{0,25}}\b{_ALC_OBRA}|concluy(?:o|eron)[^,.;]{{0,25}}\b{_ALC_OBRA}|"
     rf"{_ALC_OBRA}[^,.;]{{0,25}}\b(?:(?:termin|finaliz|complet){_ALC_HECHO}|concluy(?:o|eron)|concluid[oa]s?)"],
]]
_ALC_IRREAL = re.compile(
    r"\b(?:no|sin|falta\w*|pendientes?|cuando|si|hasta|sera|seran|sea|sean|ser|podri\w+|habri\w+|deb\w+|espera\w*|preve\w*|"
    r"proyect\w*|plan\w*|antes de)\s+(?:\w+\s+){0,3}$")
_ALC_ORGANO = re.compile(r"(\bcomision(?:(?! aprob)[^,.;]){0,60}?) (?:de la|del|en la|en el) (?:camara|senado|congreso)(?: de diputad\w+)?")

_ALC_INF = r"([a-zñ]{3,}(?:ar|er|ir))(?:se|l[oa]s?|les?)?\b"
_ALC_ESTUDIA = r"(?:viabilidad|factibilidad|posibilidad|conveniencia|alternativa|opcion|idea)"
_ALC_PROPONE = re.compile(
    r"\b(?:(?:estudi|evalu|analiz|explor|propon|propus|recomend|sug(?:er|ir|ier)|pidi|pide|solicit|plante|discut|debat|baraj|podri)\w*|"
    rf"{_ALC_ESTUDIA})(?: al? (?:l[ao]s? )?\w+)?(?: (?:la|el|una|un|si|de|{_ALC_ESTUDIA}|tecnic[oa]|economic[oa]|\w+mente))"
    r"{0,6} " + _ALC_INF)
_ALC_PLANEA = re.compile(
    r"\b(?:busca|pretend|planea|planific|preve|proyecta|anunci|compromet|promet|espera|quier|aspira)\w*(?: a)? " + _ALC_INF)
_ALC_ABIERTO = _alc_rx(
    r"propuest\w*|propon\w*|propus\w*|recomend\w*|pid\w+|peticion\w*|solicit\w*|plante\w*|discut\w*|debat\w*|baraj\w*|explor\w*|"
    r"viabilidad|factibilidad|busca\w*|pretend\w*|plane\w*|planes?|preve\w*|previst\w*|proyect\w*|anunci\w*|compromi\w*|"
    r"compromet\w*|promet\w*|promes\w*|espera\w*|quier\w*|aspira\w*|metas?|objetivos?|si")
# Encargar o pedir algo ya es cumplir buena parte del compromiso.
_ALC_TRAMITE = frozenset("encargar solicitar pedir estudiar evaluar analizar revisar convocar informar poder hacer tener lugar".split())


def _alc_etapa(frase, escala):
    """Etapa más alta afirmada y etapas negadas o pendientes."""
    afirmada, negadas = 0, set()
    for n, rx in enumerate(escala, 1):
        for m in rx.finditer(frase):
            if n > 1 and _ALC_IRREAL.search(frase[:m.start()]):
                negadas.add(n)
            else:
                afirmada = max(afirmada, n)
    return afirmada, negadas


def _alc_realiza(inf, frase, plan):
    """¿La frase da por hecha (o, si solo se proponía, por decidida) la acción?"""
    for m in re.finditer(r"[a-zñ]{4,}", frase):
        w, antes = m.group(), frase[:m.start()]
        if not (_alc_mismo(inf, w) or re.fullmatch(inf[:-2] + r"(?:i?o|aron|ieron|[ai]d[oa]s?)", w)) or w.endswith(("miento", "cion")) or _ALC_NEGADO.search(antes):
            continue
        if re.search(r"(?:o|on)$", w) and (w == inf[:-2] + "o" or not re.search(r"[ai]do$", w)) and not _ALC_DET.search(antes):
            return True
        if re.search(r"[ai]d[oa]s?$", w) and re.search(r"\b(?:fue|fueron|ha|han|quedo|quedaron|ya (?:esta|estan)) $", antes):
            return True
        if not plan and (w in (inf + "a", inf + "an") or w.startswith(inf) and re.search(
                r"\b(?:acord|decidi|resolvi|aprob|comenz|empez)\w+(?: a)? $", antes)):
            return True
    return False


def _alc_estado(a, b, otras=()):
    x, y = (_ALC_ORGANO.sub(r"\1", f) for f in (a, b))
    for escala in _ALC_ETAPAS:
        (previa, negadas), (nueva, _) = _alc_etapa(x, escala), _alc_etapa(y, escala)
        if nueva > previa and (previa or nueva in negadas) and not any(
                _alc_etapa(_ALC_ORGANO.sub(r"\1", c), escala)[0] >= nueva for c in otras):
            return True
    if _ALC_ABIERTO.search(b) or _ALC_DUDA.search(b):
        return False
    return any(m.group(1) not in _ALC_TRAMITE and not _alc_realiza(m.group(1), a[:m.start()], plan)
               and _alc_realiza(m.group(1), b, plan) and not any(_alc_realiza(m.group(1), c, plan) for c in otras)
               for rx, plan in ((_ALC_PROPONE, False), (_ALC_PLANEA, True)) for m in rx.finditer(a))


# --- Alcance: base de una proporción, excepciones, cuantificadores y cotas ----

_ALC_TASA = r"(?:\d+(?:[.,]\d+)*(?:\s?%| por ciento)?|mitad|tercio|cuarto|quinto|mayoria)"
_ALC_DICE = r"(?:dic|dij|afirm|declar|señal|asegur|sost|cre|opin|reconoc|indic|consider|piens|estim|prefier|quier)"
_ALC_BASE = re.compile(  # «el 30 % de los contratos …» o «entre los contratos …, el 30 %»
    rf"\b({_ALC_TASA}) (?:de|entre) (tod[oa]s? )?(?:los|las|la|el) ([a-zñ]+)([^,;.]*)|"
    rf"^(?:de|entre) (tod[oa]s? )?(?:los|las) ([a-zñ]+)([^,;.]*), (?:el |la |un |una )?({_ALC_TASA})")
_ALC_RESTRINGE = re.compile(
    rf"^(?:(?! {_ALC_DICE})[^,;.])*?(?: que | cuy[oa]s? | con | sin |(?<! de) [a-zñ]{{3,}}[ai]d[oa]s\b| inscrit| valid| de (?:la|una) (?:muestra|encuesta))")
_ALC_MUESTRA = _alc_rx(
    r"muestras?|muestreo|encuestas?|sondeos?|encuestad[oa]s?|consultad[oa]s?|inspeccionad[oa]s?|revisad[oa]s?|visitad[oa]s?|"
    r"fiscalizad[oa]s?|analizad[oa]s?|entrevistad[oa]s?|participantes?|respuestas?|valid[oa]s?")
_ALC_GRUPO = re.compile(
    r"\b(?:los|las) ([a-zñ]+)(?: (?!que\b)[a-zñ]+){0,4}? (?:que (?!no\b)(?:se )?([a-zñ]+)([^,;.]*)|"
    r"((?:encuest|consult|inspeccion|revis|visit|fiscaliz|analiz|entrevist)ad[oa]s|inscrit[oa]s)\b)")
_ALC_RESPONDE = _alc_rx(r"respond\w+|contest\w+|complet\w+|respuestas?")
_ALC_CONVOCADO = _alc_rx(r"(?:incluid|consultad|convocad|invitad|contactad|encuestad)[oa]s?")
_ALC_TODOS = re.compile(
    r"(?<!casi )(?<!no )(?<!de )\b(?:tod[oa]s (?:l[oa]s|sus)|la totalidad de l[oa]s|cada un[oa] de l[oa]s|ningun[oa]?)(?: \d+)? ([a-zñ]+)")
_ALC_PARCIAL = re.compile(
    rf"\b(?:la mayoria de|casi tod[oa]s|parte de|(?:la )?{_ALC_TASA} de|algun[oa]s(?: de)?|vari[oa]s(?: de)?|much[oa]s(?: de)?|"
    r"poc[oa]s(?: de)?)(?: l[oa]s| sus)?(?: \d+)? ([a-zñ]+)")
_ALC_EXCEPTO = _alc_rx(r"salvo|excepto|(?:a|con) (?:la )?(?:unica )?excepcion|exceptu\w+|menos (?:el|la|los|las|en|uno|una)")
_ALC_MATIZA = _alc_rx(r"que|pero|aunque|no|sin|solo|unic[oa]s?|rest\w+|demas|otr[oa]s?|casi|mayoria|\d+")
_ALC_SOLO = re.compile(r"(?<!no )(?<!tan )\b(?:solo|solamente|unicamente|exclusivamente)\b")
_ALC_NO_SOLO = _alc_rx(r"no (?:solo|solamente|unicamente|exclusivamente|se limit\w+|esta limitad[oa])")
_ALC_LOCAL = _alc_rx(
    r"no (?:es|son|era|constituye) (?:una muestra )?representativ\w+|no representan?|"
    r"no (?:se )?(?:permiten?|pueden?|es posible) (?:extrapol|generaliz|proyect)\w+")
_ALC_GENERAL = _alc_rx(r"tod[oa] (?:el|la) (?:pais|region|comuna|ciudad|poblacion)|a nivel nacional|l[oa]s chilen[oa]s|"
                       r"la poblacion|l[oa]s habitantes|el pais")
_ALC_COTAS = [re.compile(x + r" (?:l[oa]s |un[oa]s )?(\d+(?:[.,]\d+)*)(?! de (?:enero|febrero|marzo|abril|mayo|junio|julio|"
                         r"agosto|septiembre|octubre|noviembre|diciembre)|:|[.,]?\d)") for x in (
    r"(?:\b(?:al menos|por lo menos|como minimo|un minimo de|no menos de)|(?<!no )\bmas de)",
    r"(?:\b(?:a lo mas|a lo sumo|como maximo|un maximo de|no mas de|hasta)|(?<!no )\bmenos de)")]


def _alc_bases(frase):
    """(proporción, totalizador, núcleo, modificadores) de cada base explícita."""
    for m in _ALC_BASE.finditer(frase):
        tasa, todo, nucleo, resto = m.group(1, 2, 3, 4) if m.group(1) else m.group(8, 5, 6, 7)
        yield re.sub(r"\s?%| por ciento", "%", tasa), bool(todo), _alc_raiz(nucleo), resto


def _alc_grupos(frase):
    """Grupos restringidos: núcleo y raíces de su requisito («los socios que votaron»)."""
    return [(_alc_raiz(m.group(1)), set(_alc_raices(" ".join(filter(None, m.groups()[1:])))[:2]))
            for m in _ALC_GRUPO.finditer(frase)]


def _alc_base_ampliada(a, b):
    raices, tasas = set(_alc_raices(b)), {re.sub(r"\s?%| por ciento", "%", t) for t in re.findall(rf"\b{_ALC_TASA}", a)}
    previas = {t: (todo, n, r) for t, todo, n, r in _alc_bases(a)}
    grupos = _alc_grupos(a)
    for tasa, todo, nucleo, resto in _alc_bases(b):
        # Quienes respondieron no son todos los consultados.
        contaron = re.search(r"\b(?:respondi|contesta)\w+( (?:solo )?\d)?", a)
        if (contaron and (contaron.group(1) or not _ALC_CONVOCADO.search(a))
                and _ALC_CONVOCADO.search(resto) and not _ALC_RESPONDE.search(b)):
            return True
        if tasa not in tasas:
            continue
        if todo and tasa in previas and not previas[tasa][0]:
            # «Los puentes de madera» no son «todos los puentes».
            m = re.match(r"(?: [a-zñ]+)?? del? (?:l[ao]s? )?([a-zñ]{4,})", previas[tasa][2])
            if m and _alc_raiz(m.group(1)) not in raices:
                return True
        if _ALC_RESTRINGE.search(resto) or _ALC_MUESTRA.search(b):
            continue
        if tasa in previas and re.search(
                r"\b(?:muestra|(?:valid|encuestad|consultad|inspeccionad|entrevistad)[oa]s)\b", previas[tasa][2]):
            return True
        if any(n == nucleo and rasgos and not rasgos & raices for n, rasgos in grupos):
            return True
    return False


def _alc_alcance(a, b):
    if _alc_base_ampliada(a, b):
        return True
    total, parcial = ({_alc_raiz(n) for n in rx.findall(f)} for f, rx in ((b, _ALC_TODOS), (a, _ALC_PARCIAL)))
    if total and _ALC_EXCEPTO.search(a) and not _ALC_EXCEPTO.search(b) and not _ALC_MATIZA.search(b):
        return True
    if (total & parcial) - {_alc_raiz(n) for n in _ALC_TODOS.findall(a) + _ALC_PARCIAL.findall(b)}:
        return True
    # «Todas las embarcaciones» cuando la fuente nombra solo las que cumplen un requisito.
    raices = set(_alc_raices(b))
    if not _ALC_TODOS.search(a) and any(n in total and r and not r & raices for n, r in _alc_grupos(a)):
        return True
    if _ALC_SOLO.search(a) and _ALC_NO_SOLO.search(b) and not _ALC_NO_SOLO.search(a):
        return True
    if _ALC_LOCAL.search(a) and _ALC_GENERAL.search(b) and not _ALC_LOCAL.search(b) and not _ALC_GENERAL.search(a):
        return True
    (pa, ta), (pb, tb) = ([set(rx.findall(f)) for rx in _ALC_COTAS] for f in (a, b))
    return bool((pa - ta) & (tb - pb) or (ta - pa) & (pb - tb))


def _v8_alcance(a, b, otras=()):
    """Contradicción de alta precisión entre una oración de la fuente y otra del texto, o None.

    ``otras`` (opcional) son las demás oraciones plegadas de la fuente. Evita objetar
    un estado posterior o una causa que la fuente documenta en otro lugar.
    """
    if _alc_ausencia(a, b):
        return "ausencia"
    if _alc_causa(a, b) and not any(
            c & c2 and e & e2 for f in otras for c, e in _alc_causas(f) for c2, e2 in _alc_causas(b)):
        return "causa"
    if _alc_polaridad(a, b):
        return "negacion"
    if _alc_alcance(a, b):
        return "alcance"
    return "estado" if _alc_estado(a, b, otras) else None


# Atribución de acciones y declaraciones en estilo directo e indirecto.
_ACT_STOP = frozenset(
    "el la los las un una unos unas al del de a ante bajo cabe con contra desde durante en entre hacia hasta "
    "mediante para por segun sin sobre tras versus via y e o u ni que quien quienes cual cuales cuyo cuya cuyos "
    "cuyas donde cuando como cuanto porque pues pero sino aunque mientras si ya aun todavia tambien solo ademas "
    "mas menos muy tan tanto demasiado casi apenas aqui alli alla ahi antes despues luego ahora ayer hoy mañana "
    "entonces esto esta este estos estas eso esa ese esos esas aquello aquella aquel aquellos aquellas su sus "
    "mi mis tu tus nuestro nuestra nuestros nuestras se me te le les lo nos os yo ella ellos ellas mismo misma "
    "mismos mismas propio propia propios propias otro otra otros otras todo toda todos todas cada algun alguna "
    "algunos algunas ningun ninguna varios varias dicho dicha dichos dichas tal tales ambos ambas ser es son fue "
    "fueron era eran sera seran seria serian sea sean sido estar esta estan estuvo estuvieron estaba estaban "
    "estara estaran estado haber ha han habia habian hubo habra habria hay poder puede pueden pudo pudieron "
    "podra podria podrian deber debe deben debia debera deberia tener tiene tienen tuvo tuvieron tenia tendra "
    "hacer hace hacen hizo hicieron hacia hara hecho seguir sigue siguen siguio seguira quedar queda quedan quedo "
    "quedaron pasar pasa paso volver volvio llegar llego lograr logro buscar busca buscaron tratar trata ir va "
    "van venir vino vinieron dar dio dieron ver vio vieron saber sabe supo decir dijo dice dicen".split()
)

_ACT_DOC = frozenset(
    "informe reporte estudio balance catastro sondeo encuesta consulta auditoria dictamen fallo resolucion "
    "oficio boletin acta minuta registro documento analisis evaluacion calculo estimacion proyeccion propuesta "
    "iniciativa medicion traduccion version postura opinion dato cifra comunicado declaracion presentacion carta "
    "plan proyecto programa borrador solicitud pedido denuncia acusacion reclamo recurso trabajo obra texto "
    "rendicion catalogo nomina parte libro cuaderno ficha transcripcion".split()
)

_ACT_ORG = frozenset(
    "ministerio subsecretaria secretaria seremi superintendencia direccion servicio contraloria fiscalia "
    "tribunal corte juzgado camara senado congreso parlamento comision comite consejo concejo gobierno "
    "presidencia estado municipio municipalidad corporacion fundacion asociacion agrupacion organizacion "
    "sindicato gremio federacion confederacion cooperativa colegio instituto universidad facultad centro "
    "observatorio laboratorio hospital clinica consultorio escuela liceo academia banco empresa compañia "
    "compania concesionaria constructora consultora minera naviera aerolinea sanitaria electrica aseguradora "
    "editorial diario revista canal radio agencia oficina unidad departamento division gerencia directorio "
    "directiva mesa junta asamblea club equipo brigada cuadrilla policia carabineros armada ejercito bomberos "
    "capitania archivo museo biblioteca cineteca mercado feria vivero central estacion puerto terminal cartera "
    "reparticion entidad organismo institucion autoridad defensoria tesoreria aduana correos notaria partido "
    "bancada bloque movimiento colectivo alianza consorcio sociedad firma holding cadena grupo comunidad "
    "plantel establecimiento recinto".split()
)

_ACT_ROL = frozenset(
    "alcalde alcaldesa concejal concejala gobernador gobernadora delegado delegada ministro ministra "
    "subsecretario subsecretaria diputado diputada senador senadora presidente presidenta vicepresidente "
    "vicepresidenta director directora subdirector subdirectora jefe jefa gerente gerenta rector rectora "
    "decano decana fiscal juez jueza magistrado magistrada contralor contralora superintendente intendente "
    "vocero vocera portavoz secretario secretaria tesorero tesorera coordinador coordinadora encargado encargada "
    "responsable titular representante dirigente dirigenta lider abogado abogada medico medica doctor doctora "
    "ingeniero ingeniera geografo geografa arquitecto arquitecta economista investigador investigadora "
    "cientifico cientifica academico academica especialista experto experta analista auditor auditora inspector "
    "inspectora tecnico tecnica perito arqueologo arqueologa editor editora periodista columnista autor autora "
    "escritor escritora fotografo fotografa profesor profesora docente bibliotecario bibliotecaria operador "
    "operadora funcionario funcionaria trabajador trabajadora empleado empleada obrero pescador agricultor "
    "feriante comerciante empresario sostenedor dueño dueña propietario propietaria socio socia vecino vecina "
    "residente habitante ciudadano usuario cliente paciente estudiante alumno alumna escolar apoderado padre "
    "madre hijo hija hermano hermana nieto nieta familia cuidador cuidadora beneficiario postulante demandante "
    "demandado querellante imputado testigo victima chofer conductor transportista asesor asesora consultor "
    "consultora integrante miembro delegacion parlamentario edil oficial comandante general coronel capitan".split()
)

_ACT_INTERNOS = frozenset(
    "equipo personal tecnico tecnica inspector inspectora cuadrilla brigada asesor asesora integrante miembro "
    "secretaria secretario tesorero tesorera funcionaria funcionario taller panel tablero medidores operadora "
    "operador encargado encargada vocero vocera representante titular responsable oficina unidad departamento "
    "area directiva".split()
)

_ACT_GENERICOS = frozenset(
    "compañia compania empresa firma sociedad cartera reparticion entidad organismo institucion autoridad ente "
    "instancia plantel establecimiento recinto organizacion agrupacion medio".split()
)

_ACT_ADJ_GEN = frozenset(
    "local regional nacional municipal publico publica chileno chilena propio propia mismo misma central general "
    "mayor menor nuevo nueva comunal estatal primer primera primero segundo segunda tercer tercera cuarto cuarta "
    "ultimo ultima anterior posterior siguiente actual pasado pasada reciente unico unica restante".split()
)

_ACT_HIPERONIMOS = {
    "compañia": frozenset({"empresa", "minera", "naviera", "constructora", "consultora", "concesionaria",
                           "sanitaria", "electrica", "aerolinea", "aseguradora", "firma", "sociedad", "holding"}),
    "compania": frozenset({"empresa", "minera", "naviera", "constructora", "consultora", "concesionaria",
                           "sanitaria", "electrica", "aerolinea", "aseguradora", "firma", "sociedad", "holding"}),
    "empresa": frozenset({"compañia", "compania", "minera", "naviera", "constructora", "consultora",
                          "concesionaria", "sanitaria", "electrica", "aerolinea", "aseguradora", "firma", "sociedad"}),
    "firma": frozenset({"empresa", "compañia", "compania", "consultora", "constructora", "minera", "naviera"}),
    "cartera": frozenset({"ministerio", "subsecretaria"}),
    "reparticion": frozenset({"seremi", "direccion", "servicio", "superintendencia", "ministerio", "subsecretaria",
                              "secretaria", "oficina", "unidad", "departamento", "contraloria"}),
    "entidad": _ACT_ORG, "organismo": _ACT_ORG, "institucion": _ACT_ORG,
    "organizacion": frozenset({"asociacion", "agrupacion", "sindicato", "gremio", "federacion", "confederacion",
                               "cooperativa", "fundacion", "corporacion", "junta", "colectivo", "alianza"}),
    "autoridad": frozenset({"alcalde", "alcaldesa", "ministro", "ministra", "subsecretario", "subsecretaria",
                            "seremi", "director", "directora", "superintendente", "gobernador", "gobernadora",
                            "delegado", "delegada", "municipio", "municipalidad", "gobierno", "ministerio",
                            "contraloria", "fiscalia", "superintendencia"}),
    "edil": frozenset({"alcalde", "alcaldesa", "concejal", "concejala"}),
    "plantel": frozenset({"universidad", "escuela", "liceo", "colegio", "instituto", "academia"}),
    "municipio": frozenset({"municipalidad"}), "municipalidad": frozenset({"municipio"}),
    "medio": frozenset({"diario", "revista", "canal", "radio", "editorial"}),
}

_ACT_INANIMADO = frozenset(
    "lluvia incendio fuego temporal marejada socavon humedal bosque estero cuenca ribera canal embalse pozo "
    "plazo fecha precio costo tarifa cuota tasa nivel caudal tramo obra camino puente calle pasaje ciclovia "
    "lancha barco bus tren vehiculo agua fruta basura ruido miel jurel erizo loco tinta ceramica vasija muestra "
    "frasco imagen estuario señal antena regla baranda pasarela luminaria juego cortometraje pelicula instrumento "
    "asistencia puesto bicicleta equipaje medicamento porcentaje total promedio media alza baja caida aumento "
    "reduccion cambio retraso atraso falla problema medida ley norma ordenanza articulo fondo recurso presupuesto "
    "licitacion contrato convenio acuerdo votacion sesion audiencia visita viaje recorrido sistema trazado veda "
    "periodo temporada invierno verano semana mes año dia red vivienda casa local predio ficha orden cupon "
    "boleto entrada pasaje boleta factura pago multa bono subsidio beca cupo turno jornada permiso certificado "
    "enlace cinta audio foto fotografia negativo prologo plano bote chaleco arbol planta semaforo cruce espacio "
    "lugar sector zona cota pendiente borde reverso manuscrito calendario libreta tabla grafico planilla columna "
    "portal formulario cartola sede muelle paradero estadio graderia piscina gimnasio internado residencia "
    "circunvalacion faja fosa tranque sendero sensor panel flujo faena control proceso resultado hallazgo "
    "observacion indicacion enmienda oferta cargo procedimiento sentencia decision preferencia prioridad peticion "
    "queja atencion prestamo inscripcion recalada desembarque espera ocupacion cobertura produccion extraccion "
    "reparacion mantencion pavimentacion evacuacion reforestacion salinidad operacion continuidad disponibilidad "
    "exigencia recepcion parada ensayo concierto funcion regata festival concurso discusion debate tramite "
    "cierre inicio apertura entrega toma uso consumo ahorro perdida ganancia diferencia crecimiento retroceso "
    "avance impacto efecto causa motivo razon origen destino limite alcance resumen titulo bajada cuerpo texto "
    "hecho situacion fenomeno solucion respuesta pregunta copia sobre folio despacho envio retiro listado lista "
    "serie indice margen marca grado tipo clase forma modo parte mitad tercio cuarto doble triple resto mayoria "
    "minoria conjunto ciclo etapa fase paso punto vez arranque suministro pista".split()
)

_ACT_VERBO_GRUPOS = [
    frozenset({"propus", "propon", "propuest", "plante", "sugir", "suger"}),
    frozenset({"pid", "ped", "solicit", "exig", "requir", "requer", "demand"}),
    frozenset({"prepar", "elabor", "confeccion", "diseñ", "redact", "hic", "hiz", "realiz"}),
    frozenset({"estim", "calcul", "cifr", "proyect", "prev", "evalu", "med", "mid"}),
    frozenset({"advirt", "advert", "alert", "avis"}),
    frozenset({"acus", "denunci", "imput", "culp", "responsabiliz", "responsabl"}),
    frozenset({"prest", "facilit", "cedi", "aport", "entreg"}),
    frozenset({"conserv", "guard", "custodi", "mantuv", "mantien", "manten", "manos"}),
    frozenset({"traduj", "traduc", "traduccion"}),
    frozenset({"escrib", "redact", "escrit"}),
    frozenset({"deten", "detuv", "fren", "paraliz", "suspend"}),
    frozenset({"ampli", "extend", "alarg", "agrand"}),
    frozenset({"afirm", "señal", "sostuv", "sostien", "dij", "dic", "asegur", "declar", "indic", "inform", "report", "explic", "conclu", "determin"}),
    frozenset({"neg", "nieg", "descart", "rechaz", "objet", "impugn"}),
    frozenset({"confirm", "ratific", "valid", "aprob", "acog"}),
    frozenset({"mult", "sancion", "castig"}),
    frozenset({"revis", "audit", "fiscaliz", "inspeccion", "analiz", "estudi"}),
    frozenset({"financi", "coste", "pag", "subvencion"}),
    frozenset({"don", "regal", "obsequi"}),
    frozenset({"plant", "sembr"}),
    frozenset({"imprim", "impres"}),
]
_ACT_VERBO_A_GRUPO = {r: idx for idx, g in enumerate(_ACT_VERBO_GRUPOS) for r in g}

_ACT_V_ATRIB_RX = (
    r"(?:dij(?:o|eron)|dic(?:e|en)|sostuv(?:o|ieron)|sostien(?:e|en)|propus(?:o|ieron)|propon(?:e|en)|"
    r"pid(?:io|e|en|ieron)|neg(?:o|aron)|nieg(?:a|an)|concluy(?:o|eron)|concluy(?:e|en)|concluye|"
    r"prev(?:e|en|eia|io)|atribuy(?:o|e|en|eron)|mid(?:io|e|en|ieron)|resolv(?:io|ieron)|resuelv(?:e|en)|"
    r"acog(?:io|e|ieron)|difund(?:io|e|ieron)|remit(?:io|ieron)|hic(?:ieron)|hiz(?:o)|hac(?:e|en)|"
    r"traduj(?:o|eron)|traduc(?:e|en)|escrib(?:io|e|en|ieron)|ofrec(?:io|e|ieron)|respond(?:io|e|ieron)|"
    r"defend(?:io|e|ieron)|opus(?:o|ieron)|construy(?:o|eron)|detuv(?:o|ieron)|mantuv(?:o|ieron)|mantien(?:e|en)|"
    r"reduj(?:o|eron)|extend(?:io|ieron)|abr(?:io|e|ieron)|disp(?:uso|one|usieron)|imp(?:uso|one|usieron)|"
    r"conced(?:io|e|ieron)|prohib(?:io|e|ieron)|permit(?:io|e|ieron)|desmint(?:io|ieron)|desmient(?:e|en)|"
    r"rebat(?:io|ieron)|pronunci(?:a|o|aron)|reconoc(?:io|e|en|ieron)|admit(?:io|e|en|ieron)|añad(?:io|e|en|ieron)|"
    r"advirt(?:io|ieron)|adviert(?:e|en)|suspend(?:io|ieron)|revisar(?:a|an)|fall(?:o|aron)|"
    r"(?:afirm|señal|estim|calcul|acus|denunci|asegur|explic|indic|plante|solicit|exig|descart|confirm|"
    r"determin|inform|report|cifr|culp|responsabiliz|agreg|precis|recalc|declar|manifest|record|observ|"
    r"cuestion|critic|alert|proyect|evalu|revis|audit|fiscaliz|sancion|mult|demand|querell|ofici|orden|"
    r"dict|rechaz|aprob|objet|impugn|apel|revoc|anunci|public|entreg|present|envi|elabor|prepar|realiz|"
    r"redact|firm|financi|aport|prest|facilit|don|plant|conserv|guard|custodi|encarg|evit|contest|replic|"
    r"respald|apoy|contrat|adjudic|licit|ejecut|instal|repar|fren|aument|ampli|recort|cerr|inici|comenz|"
    r"promulg|vot|acord|formul|recomend|detect|revel|comprob|constat|establec|desestim|archiv|aplic|cobr|"
    r"pag|otorg|autoriz|exhort|inst|llam|convoc|expres|coment|subray|destac|remarc|puntualiz|reiter|ratific|"
    r"valid|refut)(?:o|a|an|aron)|"
    r"(?:exig|establec|eleg|dirig|cumpl|decid)(?:io|ieron))"
)

_ACT_V_CLITICO_RX = (
    r"(?:dij(?:o|eron)|sostuv(?:o|ieron)|propus(?:o|ieron)|pid(?:io|ieron)|neg(?:o|aron)|concluy(?:o|eron)|"
    r"mid(?:io|ieron)|resolv(?:io|ieron)|hic(?:ieron)|hiz(?:o)|traduj(?:o|eron)|escrib(?:io|ieron)|"
    r"ofrec(?:io|ieron)|construy(?:o|eron)|detuv(?:o|ieron)|mantuv(?:o|ieron)|reduj(?:o|eron)|extend(?:io|ieron)|"
    r"abr(?:io|ieron)|advirt(?:io|ieron)|suspend(?:io|ieron)|"
    r"(?:afirm|señal|estim|calcul|acus|denunci|asegur|explic|indic|plante|solicit|exig|descart|confirm|"
    r"determin|inform|report|cifr|culp|responsabiliz|aprob|rechaz|revoc|anunci|public|entreg|present|envi|"
    r"elabor|prepar|realiz|redact|firm|financi|aport|prest|facilit|don|plant|conserv|guard|custodi|encarg|"
    r"mult|sancion|demand|orden|dict|ejecut|instal|repar|fren|aument|ampli|recort|cerr|revis|audit|fiscaliz|"
    r"evalu)(?:o|aron))"
)

_ACT_RE_V_ATRIB = re.compile(r"\b" + _ACT_V_ATRIB_RX + r"\b")
_ACT_RE_PAREN_SIGLA = re.compile(r"\b((?:[a-zñ]+\s+){1,6}[a-zñ]+)\s*\(\s*([a-zñ]{2,10})\s*\)")
_ACT_RE_SPLIT_FUERTE = re.compile(
    r"\s*;\s*|,\s+(?:un dato|una cifra|una medida|una estimacion|un calculo|un informe|lo|algo)\s+que\s+|"
    r",?\s+\b(?:mientras(?:\s+que)?|en cambio|por su parte|aunque|pero|sino que|sin embargo|no obstante|porque)\b\s*"
)
_ACT_RE_SPLIT_Y = re.compile(r"(?:,\s+|\s+)y\s+")
_ACT_DOC_RX = (
    r"(?:informe|reporte|estudio|balance|calculo|estimacion|proyeccion|catastro|sondeo|encuesta|auditoria|"
    r"dictamen|fallo|resolucion|registro|documento|analisis|evaluacion|datos|cifras|version|postura|oficio|"
    r"boletin|acta|minuta|comunicado|declaracion|presentacion|medicion|consulta|propuesta|iniciativa|"
    r"traduccion|opinion|rendicion|catalogo|nomina)"
)
_ACT_PART_AGENT_RX = (
    r"(?:elaborad|realizad|preparad|emitid|publicad|calculad|estimad|propuest|aprobad|rechazad|multad|"
    r"sancionad|acusad|denunciad|demandad|entregad|financiad|traducid|escrit|firmad|dictad|ordenad|"
    r"anunciad|presentad|plantead|hech|impres|plantad|donad|ejecutad|construid|diseñad|medid|investigad|"
    r"revisad|auditad|fiscalizad|redactad|suscrit|impulsad|promovid|cread|dirigid|encabezad)[oa]s?"
)
_ACT_RE_CITA_DIRECTA = re.compile(r"[\"«“]([^\"»”]+)[\"»”]\s*,?\s*(" + _ACT_V_ATRIB_RX + r")\s+([^,.;?!]+)")
_ACT_RE_SEGUN_VERBO = re.compile(r"\bsegun\s+(?:lo\s+que\s+)?(" + _ACT_V_ATRIB_RX + r")\s+([^,.;?!]+)")
_ACT_RE_SEGUN_DOC = re.compile(
    r"\bsegun\s+(?:el\s+|la\s+|los\s+|las\s+|un\s+|una\s+)?(" + _ACT_DOC_RX + r")\s+(?:"
    + _ACT_PART_AGENT_RX + r"\s+por|de\s+(?:la|el|los|las)|del|de)\s+([^,.;?!]+)"
)
_ACT_RE_SEGUN_SIMPLE = re.compile(r"\bsegun\s+([^,.;?!]+)")
_ACT_RE_PARA_INICIO = re.compile(
    r"^(?:para|de acuerdo con|conforme a|a juicio de(?:l)?|en opinion de(?:l)?|en palabras de(?:l)?|a criterio de(?:l)?)\s+([^,.;?!]+),\s*(.+)$"
)
_ACT_RE_DE_ACUERDO = re.compile(
    r"\b(?:de acuerdo con|conforme a|a juicio de(?:l)?|en opinion de(?:l)?|en palabras de(?:l)?|a criterio de(?:l)?)\s+([^,.;?!]+)"
)
_ACT_RE_PRED_ATRIB = re.compile(
    r"\b(?:(?:es|son|fue|fueron|constituye|corresponde\s+a(?:l)?)\s+(?:una?\s+|el\s+|la\s+)?("
    + _ACT_DOC_RX + r")\s+(?:de(?:l)?|elaborad[oa]\s+por|realizad[oa]\s+por|hech[oa]\s+por)\s+"
    r"|(?:vino|provino|partio|surgio|nacio|salio)\s+de(?:l)?\s+|corri(?:o|eron)\s+por\s+cuenta\s+de(?:l)?\s+"
    r"|(?:esta|estan|sigue|siguen|quedo|quedaron|permanece|permanecen)\s+(?:en\s+manos|a\s+cargo|bajo\s+custodia|bajo\s+responsabilidad)\s+de(?:l)?\s+"
    r")([^,.;?!]+)"
)
_ACT_RE_ESCINDIDA = re.compile(r"\b(?:fue|fueron|es|son)\s+([^,.;?!]{3,70}?)\s+(?:quien|quienes)\s+(.+)$")
_ACT_RE_CLITICO_VS = re.compile(r"(?:^|\s)(?:lo|la|los|las)\s+(" + _ACT_V_CLITICO_RX + r")\s+([^,.;?!]+)")
_ACT_RE_PASIVA = re.compile(
    r"\b(?:fue|fueron|es|son|era|eran|sera|seran|ha\s+sido|han\s+sido)?\s*(" + _ACT_PART_AGENT_RX + r")\s+por\s+([^,.;?!]+)"
)
_ACT_RE_LEAD = re.compile(
    r"^(?:(?:en|tras|durante|desde|hasta|antes\s+de|despues\s+de|pese\s+a|ante|con|por|para)\s+[^,]{2,80},\s*|"
    r"(?:ayer|hoy|anoche|luego|despues|entonces|finalmente|ademas|asimismo)\s+)+"
)
_ACT_RE_PREP_SIN_COMA = re.compile(
    r"^(?:en|durante|tras|desde|hasta|entre|ante|con|por|para)\s+(?:[a-zñ0-9]+\s+){1,4}?(?=(?:el|la|los|las|un|una)\s+)"
)
_ACT_RE_OBJ_ACTOR = re.compile(r"^(?:(?:a|contra|ante)\s+(?:la|el|los|las|un|una)\s+|al\s+)([^,.;?!]+)")
_ACT_RE_ENCABEZADO = re.compile(
    r"·|^(?:fuente\s+\d|documento\s+[a-z0-9]|parte\s+de|archivo\s+de|minuta\s+de|boletin\s+de|acta\s+de|"
    r"ficha\s+de|transcripcion\s+de|cuaderno\s+de|libro\s+de|registro\s+de)\b"
)
_ACT_RE_PREP_INI = re.compile(r"\b(?:el|la|los|las|un|una|al|del|por|a|de|ante|contra|segun)\s+")
_ACT_RE_AGENTE_INTERNO = re.compile(
    r"\b(?:(?:presentad|elaborad|realizad|entregad)[oa]s?\s+por|que\s+" + _ACT_V_CLITICO_RX + r")\s+([^,.;?!]+)"
)
_ACT_CORTES_NP = frozenset(
    "que quien quienes donde cuando como porque pero sino aunque mientras en por con sin sobre entre durante "
    "tras ante desde hasta contra hacia segun a al no ya aun todavia tambien solo recien siempre nunca antes "
    "despues luego ahora ayer hoy fue fueron es son era eran sera seran ha han habia habian esta estan estuvo "
    "puede pueden podria podrian debe deben se le les lo me te nos si ni".split()
)



def _act_raiz(w):
    if len(w) <= 3:
        return w
    for pref, base in (
        ("municipi", "municip"), ("municipalidad", "municip"), ("alcald", "alcald"), ("concejal", "concejal"),
        ("diputad", "diputad"), ("senador", "senador"), ("direct", "direct"), ("trabajador", "trabajador"),
        ("escolar", "escolar"), ("vecin", "vecin"), ("geograf", "geograf"), ("editor", "editor"),
        ("fotograf", "fotograf"), ("arqueolog", "arqueolog"), ("responsab", "responsab"), ("retras", "retras"),
        ("atras", "retras"), ("inviern", "inviern"), ("invern", "inviern"),
    ):
        if w.startswith(pref):
            return base
    if len(w) > 5 and w.endswith("es") and w[-3] not in "aeiou":
        return w[:-2]
    if len(w) > 4 and w.endswith("s"):
        return w[:-1]
    return w


_ACT_ORG_RAICES = frozenset(_act_raiz(w) for w in _ACT_ORG)
_ACT_ROL_RAICES = frozenset(_act_raiz(w) for w in _ACT_ROL)
_ACT_DOC_RAICES = frozenset(_act_raiz(w) for w in _ACT_DOC)
_ACT_ADJ_RAICES = frozenset(_act_raiz(w) for w in _ACT_ADJ_GEN) - (_ACT_ORG_RAICES | _ACT_ROL_RAICES)
_ACT_INTERNOS_RAICES = frozenset(_act_raiz(w) for w in _ACT_INTERNOS)
_ACT_GENERICOS_RAICES = frozenset(_act_raiz(w) for w in _ACT_GENERICOS)
_ACT_INANIMADO_RAICES = frozenset(_act_raiz(w) for w in _ACT_INANIMADO) - (_ACT_ORG_RAICES | _ACT_ROL_RAICES)
_ACT_NO_SIGLA = (
    _ACT_STOP | _ACT_ORG | _ACT_ROL | _ACT_DOC | _ACT_ADJ_GEN | frozenset(
        "mes dia año ano hora lunes martes miercoles jueves viernes sabado domingo enero febrero marzo abril "
        "mayo junio julio agosto septiembre octubre noviembre diciembre ley red fin uso sur rio mar via voz vez "
        "pan sol luz pie gas agua aire casa obra plan peso caso meta zona pais nota vida ruta bola faja fosa veda "
        "pago bien mal gran cien mil dos tres cuatro cinco seis siete ocho nueve diez once doce ciento".split()
    )
)


def _act_stem_verbo(v):
    if not v:
        return ""
    for suf in ("ieron", "aron", "aban", "aran", "eran", "iran", "ando", "iendo", "ado", "ada", "ados", "adas",
                "ido", "ida", "idos", "idas", "ara", "era", "ira", "aba", "ian", "io", "ia", "an", "en",
                "ar", "er", "ir", "o", "a", "e"):
        if len(v) > len(suf) + 2 and v.endswith(suf):
            return v[:-len(suf)]
    return v[:6]


def _act_mismo_verbo(v1, v2):
    if not v1 or not v2:
        return False
    if v1 == v2 or _act_stem_verbo(v1) == _act_stem_verbo(v2):
        return True
    g = [next((_ACT_VERBO_A_GRUPO[c] for c in (v, _act_stem_verbo(v), v[:6], v[:5], v[:4]) if c in _ACT_VERBO_A_GRUPO), None)
         for v in (v1, v2)]
    return g[0] is not None and g[0] == g[1]


def _act_es_sigla(sig, palabras):
    if not sig or not sig.isalpha() or not (2 <= len(sig) <= 10) or sig in _ACT_NO_SIGLA or _act_raiz(sig) in _ACT_ADJ_RAICES:
        return False
    ws = [w for w in palabras if len(w) >= 2 and w not in _ACT_STOP]
    if len(ws) < 2 or sig in ws:
        return False
    ini = "".join(w[0] for w in ws)
    if sig == ini or (len(sig) >= 4 and sig.endswith("ch") and sig[:-2] == ini):
        return True
    if len(sig) == 2:
        return False
    if len(ws) >= 4 and len(sig) == len(ws) - 1:
        if any(sig == "".join(w[0] for j, w in enumerate(ws) if j != k) for k in range(1, len(ws))):
            return True
    if _act_raiz(ws[0]) not in _ACT_ORG_RAICES:
        return False
    n_s, n_w, memo = len(sig), len(ws), {}

    def dp(i, j):
        if i == n_s:
            return j == n_w or (j == n_w - 1 and _act_raiz(ws[j]) in _ACT_ADJ_RAICES)
        if j == n_w:
            return i == n_s - 2 and sig[i:] == "ch"
        k = (i, j)
        if k not in memo:
            w = ws[j]
            ok = any(sig[i : i + l] == w[:l] and dp(i + l, j + 1) for l in range(1, min(len(w), n_s - i, 5) + 1))
            if not ok and j > 0 and n_w >= 3 and _act_raiz(w) in _ACT_ADJ_RAICES:
                ok = dp(i, j + 1)
            memo[k] = ok
        return memo[k]

    return dp(0, 0)


def _act_recortar_np(bruto):
    bruto = bruto.strip(" ,.;:¿?¡!\"'«»“”()")
    if not bruto:
        return ""
    palabras = re.findall(r"[a-zñ0-9]+", bruto)
    out = []
    for idx, w in enumerate(palabras):
        if idx > 0 and (w in _ACT_CORTES_NP or _ACT_RE_V_ATRIB.fullmatch(w)):
            break
        if idx > 0 and w == "de" and idx + 1 < len(palabras):
            nxt = palabras[idx + 1]
            rn = _act_raiz(nxt)
            if nxt.isdigit() or (len(nxt) >= 5 and nxt.endswith(("ar", "er", "ir"))
                                 and rn not in _ACT_ORG_RAICES and rn not in _ACT_ROL_RAICES and rn not in _ACT_ADJ_RAICES):
                break
        if idx > 0 and w == "del" and idx + 1 < len(palabras) and palabras[idx + 1].isdigit():
            break
        if idx > 0 and w == "para" and not (idx + 1 < len(palabras) and palabras[idx + 1] in ("el", "la", "los", "las")):
            break
        if w.isdigit():
            break
        out.append(w)
        if len(out) >= 9:
            break
    while out and out[-1] in ("de", "del", "la", "el", "los", "las", "y", "e", "para", "un", "una"):
        out.pop()
    return " ".join(out)


def _act_norm_actor(bruto, explicito=False):
    np = _act_recortar_np(bruto)
    if not np:
        return None
    toks = np.split()
    propio = any(t in ("propia", "propio") for t in toks[:3])
    while toks and toks[0] in ("el", "la", "los", "las", "un", "una", "unos", "unas", "su", "sus",
                               "este", "esta", "ese", "esa", "dicho", "dicha", "propia", "propio", "mismo", "misma"):
        toks.pop(0)
    if not toks:
        return None
    if _act_raiz(toks[0]) in _ACT_DOC_RAICES and len(toks) >= 3:
        for sep_idx in range(1, min(4, len(toks))):
            if toks[sep_idx] in ("de", "del", "por") and sep_idx + 1 < len(toks):
                toks = toks[sep_idx + 1 :]
                while toks and toks[0] in ("el", "la", "los", "las", "un", "una"):
                    toks.pop(0)
                break
    if len(toks) >= 3 and toks[0] in ("equipo", "grupo", "delegacion", "directiva") and toks[1] in ("de", "del"):
        interno = toks[2:]
        while interno and interno[0] in ("el", "la", "los", "las", "un", "una"):
            interno.pop(0)
        if interno and any(_act_raiz(w) in _ACT_ORG_RAICES or _act_raiz(w) in _ACT_ROL_RAICES for w in interno):
            toks = interno
    signif = [w for w in toks if len(w) >= 2 and w not in _ACT_STOP]
    if not signif:
        return None
    r0 = _act_raiz(signif[0])
    if r0 in _ACT_INANIMADO_RAICES or r0 in _ACT_DOC_RAICES:
        return None
    if signif[0] == "corte" and len(signif) >= 2 and signif[1] in ("agua", "luz", "transito", "energia", "suministro"):
        return None
    cabezas = [w for w in signif if _act_raiz(w) in _ACT_ORG_RAICES or _act_raiz(w) in _ACT_ROL_RAICES]
    es_sigla = len(signif) == 1 and 2 <= len(signif[0]) <= 10 and signif[0] not in _ACT_NO_SIGLA and r0 not in _ACT_ADJ_RAICES
    es_persona = explicito and 2 <= len(signif) <= 3 and all(
        len(w) >= 3 and _act_raiz(w) not in (_ACT_INANIMADO_RAICES | _ACT_DOC_RAICES | _ACT_ADJ_RAICES) for w in signif
    )
    es_lugar = explicito and len(signif) == 1 and len(signif[0]) >= 4 and r0 not in (_ACT_INANIMADO_RAICES | _ACT_DOC_RAICES | _ACT_ADJ_RAICES)
    if not (cabezas or es_sigla or es_persona or es_lugar):
        return None
    if len(signif) == 1 and r0 in (_ACT_ADJ_RAICES | _ACT_INANIMADO_RAICES | _ACT_DOC_RAICES):
        return None
    stems = {_act_raiz(w) for w in signif}
    head_stems = {_act_raiz(w) for w in cabezas}
    mod_stems = {_act_raiz(w) for w in signif if w not in cabezas and _act_raiz(w) not in _ACT_ADJ_RAICES}
    interno_rol = r0 in _ACT_INTERNOS_RAICES and not any(_act_raiz(w) in (_ACT_ORG_RAICES - _ACT_INTERNOS_RAICES) for w in signif[1:])
    generico = (len(signif) == 1 and r0 in _ACT_GENERICOS_RAICES) or (
        propio and all(_act_raiz(w) in (_ACT_GENERICOS_RAICES | _ACT_ADJ_RAICES) for w in signif)
    )
    return {"raw": " ".join(toks), "toks": signif, "stems": stems, "heads": head_stems, "mods": mod_stems,
            "sigla": es_sigla, "interno": interno_rol, "generico": generico, "propio": propio}


def _act_mapa_siglas(oraciones):
    mapa = {}
    for s in oraciones:
        for m in _ACT_RE_PAREN_SIGLA.finditer(s):
            sig, palabras = m.group(2), m.group(1).split()
            for ini in range(len(palabras)):
                sub = palabras[ini:]
                if _act_es_sigla(sig, sub):
                    ent = _act_norm_actor(" ".join(sub), explicito=True)
                    if ent:
                        mapa[sig] = ent["toks"]
                    break
    return mapa


def _act_mismo_actor(a, b, alias_map=None):
    if not a or not b:
        return False
    if a["toks"] == b["toks"] or a["stems"] == b["stems"]:
        return True
    alias_map = alias_map or {}
    for x, y in ((a, b), (b, a)):
        if len(x["toks"]) == 1:
            sig = x["toks"][0]
            if sig in alias_map:
                exp = _act_norm_actor(" ".join(alias_map[sig]), explicito=True)
                if exp and (exp["stems"] <= y["stems"] or y["stems"] <= exp["stems"] or exp["toks"] == y["toks"]):
                    return True
            if _act_es_sigla(sig, y["toks"]):
                return True
        if x["generico"] and len(x["toks"]) == 1:
            hip = _ACT_HIPERONIMOS.get(x["toks"][0])
            if hip and any(w in hip for w in y["toks"]):
                return True
    sa, sb = a["stems"], b["stems"]
    if sa < sb or sb < sa:
        menor = a if len(sa) < len(sb) else b
        if any(_act_raiz(w) not in _ACT_ADJ_RAICES for w in menor["toks"]):
            return True
    if a["heads"] & b["heads"]:
        return not a["mods"] or not b["mods"] or bool(a["mods"] & b["mods"])
    if len((a["mods"] & b["mods"]) - _ACT_ADJ_RAICES) >= 2:
        return True
    for wa in a["toks"]:
        hip = _ACT_HIPERONIMOS.get(wa)
        if hip and any(wb in hip for wb in b["toks"]) and (not a["mods"] or not b["mods"] or (a["mods"] & b["mods"])):
            return True
    return False


def _act_clausulas(oracion):
    salida = []
    for p in (p.strip(" ,;.") for p in _ACT_RE_SPLIT_FUERTE.split(oracion) if p.strip(" ,;.")):
        m_y = list(_ACT_RE_SPLIT_Y.finditer(p))
        cortes, fines = [0], []
        for m in m_y:
            if _ACT_RE_V_ATRIB.search(p[cortes[-1] : m.start()]) and _ACT_RE_V_ATRIB.search(p[m.end() :]):
                fines.append(m.start())
                cortes.append(m.end())
        fines.append(len(p))
        salida.extend(seg for ini, fin in zip(cortes, fines) if (seg := p[ini:fin].strip(" ,;.")))
    return salida


def _act_extraer_actores_texto(texto, explicito=False):
    encontrados = []
    for m in _ACT_RE_PREP_INI.finditer(texto):
        ent = _act_norm_actor(texto[m.end() : m.end() + 90], explicito=explicito)
        if ent and not any(ent["toks"] == e["toks"] for e in encontrados):
            encontrados.append(ent)
    return encontrados


def _act_marco(actor, verbo, contenido, paciente=None, explicito=True, doc_cita=False, pred_foco=False):
    return {"actor": actor, "verbo": verbo, "paciente": paciente, "contenido": contenido,
            "explicito": explicito, "doc_cita": doc_cita, "pred_foco": pred_foco}


def _act_extraer_marco(clausula):
    c = clausula.strip(" .")
    if not c:
        return None
    if m := _ACT_RE_CITA_DIRECTA.search(c):
        if actor := _act_norm_actor(m.group(3), explicito=True):
            return _act_marco(actor, m.group(2), m.group(1).strip(" ,."))
    if m := _ACT_RE_SEGUN_VERBO.search(c):
        if actor := _act_norm_actor(m.group(2), explicito=True):
            return _act_marco(actor, m.group(1), (c[: m.start()] + " " + c[m.end() :]).strip(" ,."))
    if m := _ACT_RE_SEGUN_DOC.search(c):
        if actor := _act_norm_actor(m.group(2), explicito=True):
            doc_pal = m.group(1)
            verbo = doc_pal if doc_pal in ("estimacion", "calculo", "proyeccion", "propuesta", "acusacion", "denuncia", "medicion") else ""
            es_doc = doc_pal in ("balance", "rendicion", "acta", "minuta", "boletin", "oficio", "catalogo", "nomina", "registro", "documento")
            return _act_marco(actor, verbo, (c[: m.start()] + " " + c[m.end() :]).strip(" ,."), doc_cita=es_doc)
    if m := _ACT_RE_SEGUN_SIMPLE.search(c):
        if actor := _act_norm_actor(m.group(1), explicito=True):
            return _act_marco(actor, "", (c[: m.start()] + " " + c[m.end() :]).strip(" ,."))
    if m := _ACT_RE_PARA_INICIO.match(c):
        es_para = c.startswith("para ")
        actor = _act_norm_actor(m.group(1), explicito=not es_para)
        if actor and (not es_para or actor["heads"] or actor["sigla"] or len(actor["toks"]) >= 2):
            return _act_marco(actor, "", m.group(2).strip(" ,."))
    if m := _ACT_RE_DE_ACUERDO.search(c):
        if actor := _act_norm_actor(m.group(1), explicito=True):
            return _act_marco(actor, "", (c[: m.start()] + " " + c[m.end() :]).strip(" ,."))
    if m := _ACT_RE_PRED_ATRIB.search(c):
        if actor := _act_norm_actor(m.group(2), explicito=True):
            verbo = m.group(1) or ("manos" if "manos" in m.group(0) else "")
            return _act_marco(actor, verbo, c[: m.start()].strip(" ,."), pred_foco=True)
    if m := _ACT_RE_ESCINDIDA.search(c):
        if actor := _act_norm_actor(m.group(1), explicito=True):
            resto = m.group(2).strip()
            mv = _ACT_RE_V_ATRIB.search(resto)
            return _act_marco(actor, mv.group(0) if mv else "", resto)
    if m := _ACT_RE_CLITICO_VS.search(c):
        actor = _act_norm_actor(m.group(2), explicito=True)
        if actor and (actor["heads"] or actor["sigla"]):
            return _act_marco(actor, m.group(1), (c[: m.start()] + " " + m.group(1)).strip(" ,."))
    if m := _ACT_RE_PASIVA.search(c):
        if actor := _act_norm_actor(m.group(2), explicito=True):
            antes = c[: m.start()].strip(" ,.")
            paciente = _act_norm_actor(_ACT_RE_LEAD.sub("", antes), explicito=False)
            return _act_marco(actor, m.group(1), (antes + " " + m.group(1) + " " + c[m.end() :]).strip(" ,."), paciente=paciente)
    sin_lead = _ACT_RE_LEAD.sub("", c).strip()
    lead = c[: len(c) - len(sin_lead)].strip(" ,.")
    for mv in _ACT_RE_V_ATRIB.finditer(sin_lead):
        izq_raw = sin_lead[: mv.start()].strip(" ,")
        if not izq_raw or re.search(r"\bque\b", izq_raw):
            continue
        if re.search(r"\bse\s+$", sin_lead[: mv.start()]) and mv.group(0) not in ("pronuncia", "pronuncio", "encargo"):
            continue
        izq = _ACT_RE_PREP_SIN_COMA.sub("", re.split(r",|\b(?:porque|cuando|donde|mientras|aunque|pues|como)\b", izq_raw)[-1].strip()).strip()
        for _ in range(2):
            izq = re.sub(r"\s+(?:no|ya|aun|todavia|tambien|solo|recien|siempre|nunca|se|lo|la|los|las|le|les)$", "", izq)
        actor = _act_norm_actor(izq, explicito=True)
        if not actor:
            continue
        resto = sin_lead[mv.end() :].strip(" ,.")
        mo = _ACT_RE_OBJ_ACTOR.match(resto)
        paciente = _act_norm_actor(mo.group(1), explicito=False) if mo else None
        return _act_marco(actor, mv.group(0), (lead + " " + resto).strip(), paciente=paciente, explicito=False)
    return None


def _act_anclas(texto, excluir_stems=None):
    excluir = excluir_stems or set()
    nums = set(re.findall(r"\b\d+(?:[.,:]\d+)*\b", texto))
    pals = {r for w in re.findall(r"[a-zñ]{4,}", texto)
            if w not in _ACT_STOP and (r := _act_raiz(w)) not in excluir and w not in excluir}
    return nums, pals


def _act_sujeto_foco(texto):
    for w in re.findall(r"[a-zñ]{4,}", _ACT_RE_LEAD.sub("", texto.strip())):
        if w not in _ACT_STOP and _act_raiz(w) not in _ACT_ADJ_RAICES:
            return _act_raiz(w)
    return ""


_ACT_FECHA_INICIAL = re.compile(r"^(?:durante|en) (" + _FECHA_DATOS.pattern + r"),? +")
_ACT_FECHA_FINAL = re.compile(r" (?:durante|en) (" + _FECHA_DATOS.pattern + r")$")


def _act_predicado_literal(frase):
    """Separa la fecha de un predicado simple sin perder negaciones ni cifras."""
    frase = re.sub(r"^(?:por su parte|a su vez|ademas|asimismo),? +", "", frase.rstrip(" .!?"))
    inicio = _ACT_FECHA_INICIAL.match(frase)
    if inicio:
        frase = frase[inicio.end():]
    m = re.match(r"^(?:(?:el|la|los|las) )?([a-zñ]+) (?:tambien )?(.+)$", frase)
    if not m or not _ACTOR_DATOS.fullmatch(m[1]):
        return None
    final = _ACT_FECHA_FINAL.search(m[2]) if not inicio else None
    fecha = inicio or final
    predicado = m[2][:final.start()] if final else m[2]
    # «En marzo subió tarifas» y «subió tarifas en marzo» aportan las mismas pistas.
    if not fecha and len(predicado.split()) < 3:
        return None
    return m[1], predicado, fecha[1] if fecha else None


def _act_preparar_fuentes(originales):
    alias_base = _act_mapa_siglas(originales)
    marcos, actores_doc, duenos_actuales = [], [], []
    df_nums, df_pals, df_verbos = Counter(), Counter(), Counter()
    topicos_por_idx, duenos_por_idx = {}, {}
    sujetos, predicados = set(), {}

    for i, s in enumerate(originales):
        if s.startswith(("¿", "escribe ", "distingue ", "prepara ", "cuenta ", "redacta ", "arma ", "desarrolla ")) or "incluye literalmente" in s:
            continue
        simple = _act_predicado_literal(s)
        if simple:
            sujeto, predicado, fecha = simple
            sujetos.add(sujeto)
            predicados.setdefault(predicado, []).append((sujeto, fecha, i))
        if len(originales) >= 6 and _ACT_RE_ENCABEZADO.search(s) and len(s) < 160:
            parte_hdr = re.sub(r"\ba\s+(?:clubes|vecinos|usuarios|escuelas|familias)\b", "", s)
            ents_hdr = [e for e in _act_extraer_actores_texto("el " + parte_hdr, explicito=False) if not e["interno"] and e["heads"]]
            if ents_hdr:
                duenos_actuales = ents_hdr
                actores_doc.extend((i, e) for e in ents_hdr)
            continue
        duenos_por_idx[i] = list(duenos_actuales)
        ns_all, ps_all = _act_anclas(s)
        topicos_por_idx[i] = (ns_all, ps_all)
        df_nums.update(ns_all)
        df_pals.update(ps_all)
        verbos_en_s = set()
        for cl in _act_clausulas(s):
            m = _act_extraer_marco(cl)
            if m:
                m["idx"], m["clausula"] = i, cl
                m["nums"], m["pals"] = _act_anclas(m["contenido"], m["actor"]["stems"])
                m["anaforico"] = (
                    (bool(re.match(r"^(?:lo|la|los|las)\s+" + _ACT_V_CLITICO_RX + r"\b", cl)) and len(m["pals"]) <= 1)
                    or (not m["pals"] and not m["nums"])
                )
                m["foco"] = _act_sujeto_foco(m["contenido"]) if m["pred_foco"] else ""
                m["obj_actores"] = [e for e in _act_extraer_actores_texto(m["contenido"], explicito=False)
                                    if not _act_mismo_actor(e, m["actor"], alias_base)]
                marcos.append(m)
                actores_doc.append((i, m["actor"]))
                if m["paciente"]:
                    actores_doc.append((i, m["paciente"]))
                if m["verbo"]:
                    verbos_en_s.add(_act_stem_verbo(m["verbo"]))
            actores_doc.extend((i, ext) for ext in _act_extraer_actores_texto(cl, explicito=False))
        df_verbos.update(verbos_en_s)

    estado = (alias_base, marcos, actores_doc, df_nums, df_pals, df_verbos, topicos_por_idx, duenos_por_idx,
              sujetos, predicados)
    return estado


def _act_es_metonimia_interna(act_f, act_s, sf_idx, originales, duenos_por_idx, alias_map):
    if len(originales) < 5:
        return False
    duenos = duenos_por_idx.get(sf_idx) or []
    return (
        (act_s["interno"] and (len(act_s["toks"]) == 1 or any(_act_mismo_actor(act_f, d, alias_map) for d in duenos)))
        or (act_f["interno"] and (len(act_f["toks"]) == 1 or any(_act_mismo_actor(act_s, d, alias_map) for d in duenos)))
    )


def _v8_actor(originales, f, contexto=None):
    """Retorna el índice entero de la fuente que contradice la atribución en ``f``, o ``None``."""
    if not originales or not f or len(f) < 12 or f in originales:
        return None
    estado = contexto if contexto is not None else _act_preparar_fuentes(originales)
    (alias_base, marcos, actores_doc, df_nums, df_pals, df_verbos, topicos_por_idx, duenos_por_idx,
     sujetos, predicados) = estado
    simple = _act_predicado_literal(f)
    if simple and simple[0] in sujetos:
        sujeto, predicado, fecha = simple
        # La misma acción puede constar para varios sujetos. Buscar primero
        # respaldo propio, incluso si la síntesis omite una fecha de la fuente.
        origen = {actor: i for actor, cuando, i in predicados.get(predicado, ())
                  if not fecha or (cuando and len(fecha) <= len(cuando) and _misma_fecha(fecha, cuando))}
        if any(otro == sujeto or otro in _ACT_HIPERONIMOS.get(sujeto, ())
               or sujeto in _ACT_HIPERONIMOS.get(otro, ()) for otro in origen):
            return None
        if origen:
            # Puede haber varios responsables y ninguno ser el del texto.
            # Devolver un pasaje comprobable sin afirmar exclusividad.
            return min(origen.values())
    if not marcos:
        return None
    alias_f = _act_mapa_siglas([f])
    alias_map = {**alias_base, **alias_f} if alias_f else alias_base

    mejor_idx, mejor_puntaje = None, 0.0
    for cl in _act_clausulas(f):
        tf = _act_extraer_marco(cl)
        if not tf:
            continue
        act_f = tf["actor"]
        if (act_f["propio"] and act_f["generico"]) or not any(_act_mismo_actor(act_f, a, alias_map) for _, a in actores_doc):
            continue

        nums_f, pals_f = _act_anclas(tf["contenido"], act_f["stems"])
        pals_f_todo = _act_anclas(tf["contenido"])[1]
        foco_f = _act_sujeto_foco(tf["contenido"]) if tf["pred_foco"] else ""
        verbo_f, st_verbo_f = tf["verbo"], _act_stem_verbo(tf["verbo"])
        agentes_internos = (
            [e for ma in _ACT_RE_AGENTE_INTERNO.finditer(tf["contenido"]) if (e := _act_norm_actor(ma.group(1), explicito=False))]
            if tf["explicito"] else []
        )

        verbo_excl_rival = bool(
            st_verbo_f and df_verbos.get(st_verbo_f, 0) == 1
            and any(_act_stem_verbo(sf["verbo"]) == st_verbo_f and not _act_mismo_actor(act_f, sf["actor"], alias_map) for sf in marcos)
        )
        foco_excl_rival = bool(
            foco_f and df_pals.get(foco_f, 0) == 1
            and any(foco_f in sf["pals"] and not _act_mismo_actor(act_f, sf["actor"], alias_map) for sf in marcos)
        )

        respaldado = False
        for sf in marcos:
            if not _act_mismo_actor(act_f, sf["actor"], alias_map):
                continue
            if tf["paciente"] and sf["paciente"] and not _act_mismo_actor(tf["paciente"], sf["paciente"], alias_map):
                continue
            if sf["paciente"] and not (sf["paciente"]["stems"] & pals_f_todo):
                continue
            coinc_v = _act_mismo_verbo(verbo_f, sf["verbo"])
            coinc_n, coinc_p = nums_f & sf["nums"], pals_f & sf["pals"]
            if (coinc_v and (sf["anaforico"] or coinc_n or coinc_p) and (not foco_excl_rival or not tf["pred_foco"])) or (
                not verbo_excl_rival and not foco_excl_rival and (coinc_n or len(coinc_p) >= 2 or (foco_f and foco_f in sf["pals"]))
            ):
                respaldado = True
                break
        if respaldado:
            continue

        for sf in marcos:
            act_s = sf["actor"]
            if _act_mismo_actor(act_f, act_s, alias_map) or _act_es_metonimia_interna(act_f, act_s, sf["idx"], originales, duenos_por_idx, alias_map):
                continue
            if not tf["paciente"] and (
                re.search(r"\b(?:descart|neg|rechaz)\w* que\b", sf["clausula"])
                or (verbo_f and any(verbo_f in originales[k].split()
                                    for k, actor in actores_doc if k != sf["idx"] and _act_mismo_actor(act_f, actor, alias_map)))
            ):
                continue
            if tf["doc_cita"]:
                if any(_act_mismo_actor(act_f, d, alias_map) for d in (duenos_por_idx.get(sf["idx"]) or [])):
                    continue
                if any(_act_mismo_actor(ai, act_s, alias_map) for ai in agentes_internos):
                    continue

            es_obj_en_sf = bool(
                (sf["paciente"] and _act_mismo_actor(act_f, sf["paciente"], alias_map))
                or any(_act_mismo_actor(act_f, oa, alias_map) for oa in sf["obj_actores"])
            )
            intercambio = bool(
                es_obj_en_sf and ((tf["paciente"] and _act_mismo_actor(tf["paciente"], act_s, alias_map)) or (act_s["stems"] & pals_f_todo))
            )

            pals_s_eval = sf["pals"] if intercambio else (sf["pals"] - act_f["stems"])
            pals_f_eval = pals_f if intercambio else (pals_f - act_s["stems"])
            coinc_n, coinc_p = nums_f & sf["nums"], pals_f_eval & pals_s_eval
            coinc_v = _act_mismo_verbo(verbo_f, sf["verbo"])

            # En documentos extensos, compartir el tema o las cifras de una
            # tabla no basta para imputar un cambio de autor. Exigir intercambio
            # de roles o dos emisores anclados y una atribución explícita.
            if len(originales) > 4 and not intercambio:
                if not (tf["explicito"] and not tf["doc_cita"] and coinc_v and len(coinc_p) >= 2
                        and any(_act_mismo_actor(act_f, otro["actor"], alias_map) for otro in marcos)):
                    continue
            puntaje = (
                sum(2.5 if df_nums.get(n, 0) == 1 else 1.0 for n in coinc_n)
                + sum(1.5 if df_pals.get(p, 0) == 1 else 0.6 for p in coinc_p)
                + ((2.0 if st_verbo_f and df_verbos.get(st_verbo_f, 0) == 1 else 1.2) if coinc_v else 0.0)
                + (1.5 if foco_f and foco_f in pals_s_eval and df_pals.get(foco_f, 0) == 1 else 0.0)
            )
            if sf["anaforico"] and puntaje >= 1.5 and (sf["idx"] - 1) in topicos_por_idx:
                prev_n, prev_p = topicos_por_idx[sf["idx"] - 1]
                puntaje += min(1.5, 0.5 * (len(nums_f & prev_n) + len(pals_f_eval & prev_p)))
            if intercambio and (coinc_v or coinc_p or coinc_n):
                puntaje += 3.5

            umbral = 3.0 if (len(originales) <= 6 or tf["explicito"] or intercambio) else 4.0
            if puntaje >= umbral and puntaje > mejor_puntaje:
                mejor_puntaje, mejor_idx = puntaje, sf["idx"]

    return mejor_idx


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
    negacion_equivalente = (re.search(r"\bno (?:contempla|incluye|preve)\b", a)
                           and re.search(r"\b(?:descarta|excluye)\b", b))
    negacion_equivalente = negacion_equivalente or (
        ("falta de " in a and "escasez de " in b and not _NEGACION_DATOS.search(a.replace("falta de ", "")))
        or (_ALC_IGNORA.search(a) and _ALC_IGNORA.search(b))
        or (re.search(r"\bningun\w*\b", a) and _ALC_EXCEPTO.search(a) and _ALC_SOLO.search(b))
        or (re.search(r"\bno (?:autoriza|permite)\b", a) and re.search(r"\b(?:impide|prohibe)\b", b))
        or (re.search(r"\bno (?:cobr|aplic)\w+", a) and re.search(r"\b(?:libres?|exent[ao]s?) de\b", b)))
    if not negacion_equivalente and bool(_NEGACION_DATOS.search(a)) != bool(_NEGACION_DATOS.search(b)):
        if re.search(r"\bningun[ao]? otr[oa]\b", a) and not re.search(r"\botr[oa]s?\b", b):
            return None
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
    # Cambiar la presentación de una serie cronológica conserva las parejas cifra-año.
    def serie(frase):
        return set(re.findall(r"\b(\d+(?:[.,]\d+)*) (?:[a-zñ]+ ){1,5}((?:19|20)\d{2})\b", frase))
    cronologia = False
    if not edicion and na != nb and len(na) >= 4:
        pares = serie(a)
        cronologia = len(na) == len(nb) == 2 * len(pares) and pares == serie(b)
    if not cronologia and na != nb and (sorted(na) == sorted(nb) or edicion and len(na) == len(nb)):
        return "orden_cifras"
    if _cambio_unidad(a, b):
        return "unidad"
    return None


_UNIDAD_EXPLICITA = re.compile(
    r"%|puntos|kilos|gramos|toneladas|kilometros(?: cuadrados)?|metros(?: cuadrados| cubicos)?|"
    r"hectareas|litros|pesos|uf|utm|horas|minutos|segundos|dias|meses|años|"
    r"personas|habitantes|hogares|familias|viviendas|viajes|pasajeros|asistencias")


def _contradiccion_explicita(pasaje, frase, tipo):
    """Con evidencia parcial, exigir dos unidades claras o un hito fechado."""
    if tipo == "posible_cambio_unidad":
        def explicitas(texto):
            return [(n, u, p) for n, u, p in _medidas(texto) if _UNIDAD_EXPLICITA.fullmatch(u)]
        return any(x == y and (u != v or (p and q and p != q))
                   for x, u, p in explicitas(pasaje) for y, v, q in explicitas(frase))
    if tipo == "posible_cambio_fecha":
        origen, cambio = _origen_plazo(pasaje), _origen_plazo(frase)
        if origen and cambio and origen[0] == cambio[0] and origen[1] != cambio[1]:
            return True
        fechas = set(_FECHA_DATOS.findall(pasaje))
        nuevas = set(_FECHA_DATOS.findall(frase))
        return (len(fechas) > 1 and len(nuevas) == 1 and nuevas < fechas
                and _cruce_fecha(re.split(r"[.!?] +", pasaje), frase) is not None)
    return False


def _pasaje_dominante(referencia, fuentes):
    """Agrupa por línea solo si cada pasaje conserva los límites de sus oraciones."""
    if len(fuentes) <= 4 or "\n" not in referencia:
        return {}
    grupos = {}
    i = 0
    for linea in referencia.splitlines():
        oraciones = dividir_oraciones(linea)
        if oraciones != fuentes[i:i + len(oraciones)]:
            return {}
        if 1 <= len(oraciones) <= 4:
            for k in range(i, i + len(oraciones)):
                grupos[k] = (i, linea)
        i += len(oraciones)
    return grupos


_PREGUNTA_COTEJO = {
    "alcance": "¿A quiénes se observó y a qué grupo extiende el texto el resultado?",
    "negacion": "¿Qué acción se niega? Comprueba a qué parte de la frase afecta la excepción.",
    "ausencia": "¿La fuente descarta el hecho o simplemente carece de datos?",
    "fecha": "Comprueba qué ocurrió en cada fecha y desde qué hito corre el plazo.",
    "unidad": "Comprueba la unidad de cada cantidad, su frecuencia y su denominador.",
    "orden_cifras": "Vincula cada cifra con su categoría y período antes de cambiar el orden.",
    "estado": "Distingue la propuesta, el acuerdo y la ejecución. Conserva el grado de certeza.",
    "atribucion": "Identifica quién sostuvo cada afirmación y quién recibió o revisó el documento.",
    "causa": "¿Qué evidencia permite atribuir una causa en vez de registrar una coincidencia?",
    "sentido": "Verifica la dirección del cambio o la decisión registrada.",
}


def _tasas_explicitas(frase):
    return set(re.findall(r"\b(\d+(?:,\d+)?)\s*(?:%|por ciento)", frase))


def _alcance_compuesto(originales, frase, candidatos):
    """Una síntesis puede tomar el sujeto de una oración y la proporción de la siguiente."""
    # Un porcentaje asociado a un grupo específico se trasladó al total
    # aunque la fuente da otra tasa para el conjunto.
    if re.search(r"\b(?:total|en su conjunto|en total|totalidad)\b", frase):
        tasas = _tasas_explicitas(frase)
        if len(tasas) == 1:
            for k, fuente in enumerate(originales):
                if re.search(r"\b(?:total|en su conjunto|en total|totalidad)\b", fuente):
                    globales = _tasas_explicitas(fuente)
                    if globales and not globales & tasas and any(
                            tasas & _tasas_explicitas(otra)
                            for otra in originales):
                        return k, k
    for k in sorted(candidatos):
        fuente = originales[k]
        if candidatos[k] >= 3 and _ALC_TODOS.search(frase) and _alc_alcance(fuente, frase):
            return k, k
        if not k or candidatos[k] < 2:
            continue
        grupo = re.search(r"\b(?:encuesto|entrevisto|consulto|sondeo) a (?:l[oa]s )?(\w+)", originales[k-1])
        tasa = re.search(r"\b(\d+(?:,\d+)?)\s*(?:%|por ciento) de (?:ellos|ellas)\b", fuente)
        if grupo and tasa and re.search(
                rf"\b{re.escape(tasa[1])}\s*(?:%|por ciento) de (?:la poblacion|l[oa]s (?:habitantes|residentes|vecinos))\b",
                frase) and not _ALC_MUESTRA.search(frase) and grupo[1] not in frase:
            return k-1, k
    return None


def _foco_local(i, tokens, candidatos, claves, pasajes, fuentes, por_lineas, valor):
    """Recupera un pasaje con vocabulario distintivo, sin cruzar documentos."""
    if i in pasajes:
        inicio, linea = pasajes[i]
        grupo = [inicio]
        while pasajes.get(grupo[-1]+1) == pasajes[i]:
            grupo.append(grupo[-1]+1)
    elif not por_lineas:
        grupo = sorted(k for k, n in candidatos.items() if n >= 2)
        if not grupo or grupo[-1] - grupo[0] > 2 or i not in grupo:
            return None
        grupo = list(range(grupo[0], grupo[-1]+1))
        linea = " ".join(fuentes[k] for k in grupo)
    else:
        return None
    fuera = max((n for k, n in candidatos.items() if k not in grupo), default=0)
    # Con pocos indicios, conservar el contraste previo de unidades y fechas.
    previo = ((linea, False) if i in pasajes and 0.35 <= valor < 0.65
              and candidatos[i] >= max(3, fuera + 2) else None)
    if fuera > 1:
        return previo
    compartidas = [tokens & claves[k] for k in grupo]
    total = set().union(*compartidas)
    if len(total) < 4 or len(total) * 2 < len(tokens):
        return previo
    # Atribución cruzada solo si dos oraciones aportan anclas distintas.
    propias = Counter(w for s in compartidas for w in s)
    dobles = sum(sum(propias[w] == 1 for w in s) >= 2 for s in compartidas) >= 2
    return linea, dobles


def _alerta_local(foco, oracion, frase, capa):
    linea, dobles = foco
    pasaje = plegar(linea)
    # La fecha de un documento y su autor pueden ser distintos de los del hecho.
    encabezado = _ACT_RE_ENCABEZADO.search(pasaje)
    for alerta in _contrastar_oraciones(oracion, linea, capa):
        tipo = alerta["tipo"]
        if encabezado and tipo in ("posible_cambio_fecha", "posible_cambio_atribucion"):
            continue
        if (dobles and tipo == "posible_cambio_atribucion") or _contradiccion_explicita(pasaje, frase, tipo):
            return alerta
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
    pasajes = _pasaje_dominante(referencia, fuentes) if not edicion else {}
    indice, claves, actores = {}, [], []
    for i, a in enumerate(originales):
        actores.append(set(_ACTOR_DATOS.findall(a)))
        claves.append(_anclas_datos(a))
        if a.startswith(("¿", "escribe ", "distingue ")) or "incluye literalmente" in a:
            continue
        for palabra in claves[i]:
            indice.setdefault(palabra, []).append(i)
    contexto = None
    for j, f in enumerate(destino):
        if f in literales:
            continue
        tokens = _anclas_datos(f)
        candidatos = Counter(i for w in tokens for i in indice.get(w, ()))
        tipo = None
        respaldo = None
        if edicion:
            i = j
        else:
            # Dice con al menos dos anclas. Más exigente si hay muchas fuentes.
            valor, indice_neg = max(((2 * n / (len(tokens) + len(claves[i])), -i)
                                     for i, n in candidatos.items() if n >= 2), default=(0, 0))
            # Para una atribución, la cifra y el objeto ayudan a ubicar la fuente.
            presentes = set(_ACTOR_DATOS.findall(f))
            if presentes and len(fuentes) <= 4 and any(presentes & grupo for grupo in actores):
                foco = [(sum(2 if w.isdigit() else 1 for w in tokens & claves[k]
                             if len(indice.get(w, ())) == 1 and w not in {x[:6] for x in presentes}), k)
                        for k in candidatos if actores[k] and not actores[k] & presentes]
                if foco and max(foco)[0] >= 2:
                    valor, indice_neg = 1, -max(foco)[1]
            i = -indice_neg
            breve = len(fuentes) <= 4
            if breve and candidatos:
                alcance = _alcance_compuesto(originales, f, candidatos)
                if alcance:
                    i, fin = alcance
                    tipo = "alcance"
                    respaldo = " ".join(fuentes[i:fin+1])
            if breve and candidatos and not tipo:
                origen = _origen_plazo(f)
                for k in sorted(candidatos):
                    previo = _origen_plazo(originales[k])
                    if origen and previo and origen[0] == previo[0] and origen[1] != previo[1]:
                        i, tipo = k, "fecha"
                        break
                    if (candidatos[k] >= 2 and _cambio_unidad(originales[k], f)
                            and _cambio_unidad(" ".join(originales), f)):
                        i, tipo = k, "unidad"
                        break
            if breve and not tipo and valor >= 0.25:
                cruce = _cruce_fecha(originales, f)
                if cruce is not None:
                    i, tipo = cruce, "fecha"
            if breve and not tipo:
                # La fecha puede corresponder a un segundo hito expresado con
                # otro verbo. Alinear por evento antes de comparar fechas.
                hitos = set(_hitos_fechados(f))
                concordantes = [k for k in candidatos if hitos.intersection(_hitos_fechados(originales[k]))]
                if len(concordantes) == 1:
                    i = concordantes[0]
            if originales and not tipo and not (_ALC_IGNORA.search(f) and _ALC_IGNORA.search(originales[i])):
                if contexto is None:
                    contexto = _act_preparar_fuentes(originales)
                actor = _v8_actor(originales, f, contexto)
                if actor is not None:
                    i, tipo = actor, "atribucion"
            if not tipo and not breve and candidatos[i] >= 2:
                foco = _foco_local(i, tokens, candidatos, claves, pasajes, fuentes, "\n" in referencia, valor)
                if foco:
                    alerta = _alerta_local(foco, oraciones[j], f, capa)
                    if alerta:
                        yield alerta
                        continue
            if not tipo and valor < (0.40 if breve else 0.65):
                continue
        tipo = tipo or _cambio_local(originales[i], f, edicion)
        if tipo == "fecha" and not edicion and len(originales) <= 4 and any(
            set(_hitos_fechados(f)) & set(_hitos_fechados(t)) for t in originales if t != originales[i]
        ) and _cruce_fecha(originales, f) is None:
            tipo = None
        if not tipo:
            tipo = _v8_alcance(originales[i], f, originales[:i] + originales[i+1:])
        if tipo:
            original = respaldo or fuentes[i]
            yield {"tipo": "posible_cambio_" + tipo, "categoria": "fidelidad", "capa": capa,
                   "fragmento": oraciones[j][:240], "fuente": original[:240],
                   "consejo": _PREGUNTA_COTEJO.get(tipo, "Comprueba la afirmación contra la fuente.")}


def _sin_duplicados(pares):
    objeto = dict(pares)
    if len(objeto) != len(pares):
        raise ValueError("El JSON contiene claves duplicadas.")
    return objeto


# H se ejecuta fuera del proceso editorial. No usarlo en la nota ni en la selección.
_UMBRAL_H = 2.9342750911906195
_AVISO_H = "Indicio experimental. No determina autoría ni calidad. La ausencia de señal no acredita origen humano."
_MOTOR_H = "e5e7fdf03d041789723fc2b69285e760cd269b6c03a482ada6d14a1cdf6beeb0"


def _medir_h(texto):
    base = {"version": "H/1", "aviso": _AVISO_H, "umbral": _UMBRAL_H}

    def abstener(motivo):
        return {**base, "estado": "abstencion", "motivo": motivo}

    # Las tres eliminaciones son las únicas que pueden cambiar el conteo
    # antes de la normalización completa del motor. No se envía el resto.
    palabras = texto.translate({0x200B: None, 0xFEFF: None, 0xAD: None}).split(None, 160)
    if len(palabras) < 160:
        return abstener("menos_de_160_palabras")
    try:
        entrada = " ".join(palabras[:160]).encode("utf-8")
        if len(entrada) > 65536:
            return abstener("fuera_de_soporte")
        ruta = (Path.home() / ".local/share/cadencia-cl/h-1").resolve()
        python = ruta / "venv/bin/python"
        motor = ruta / "motor.py"
        if not python.is_file() or not motor.is_file():
            return abstener("sin_instalar")
        if hashlib.sha256(motor.read_bytes()).hexdigest() != _MOTOR_H:
            return abstener("motor_incompatible")
        p = subprocess.run(
            [str(python), "-I", "-B", str(motor)], input=entrada, cwd=ruta,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30, check=False,
            env={**os.environ, "HF_HUB_OFFLINE": "1", "TOKENIZERS_PARALLELISM": "false",
                 "OMP_NUM_THREADS": "2", "VECLIB_MAXIMUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "2"},
        )
        if p.returncode:
            return abstener("ocupado" if p.returncode == 75 else "fallo_motor")
        valor = json.loads(p.stdout)
        if valor is None:
            return abstener("fuera_de_soporte")
        if type(valor) is not float or not math.isfinite(valor) or abs(valor) > 6:
            return abstener("resultado_invalido")
    except subprocess.TimeoutExpired:
        return abstener("tiempo_agotado")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return abstener("fallo_motor")
    return {**base, "estado": "senal" if valor > _UMBRAL_H else "sin_senal",
            "examinadas": 160, "margen": valor}


def mensaje_h(h):
    if h["estado"] == "abstencion":
        return f"H se abstuvo ({h['motivo']}). Se conserva la firma anterior."
    estado = "Señal de texto generado por IA" if h["estado"] == "senal" else "Sin señal de IA"
    return f"H · {estado} en las primeras 160 palabras. {h['aviso']}"


def revisar(texto, genero="auto", min_palabras=None, max_palabras=None, pauta=None, permitir_markdown=False,
            formato=None, umbral=None, max_chars_post=None, evidencia=None, capas=None,
            min_resumen=None, max_resumen=None, segundos=None, ppm=None, detector_h=False):
    """Revisa ``texto`` y devuelve un dict con nota, veredicto y problemas."""
    datos = genero == "reportaje_datos"
    if genero != "guion" and (segundos is not None or ppm is not None):
        raise ValueError("La duración en segundos requiere el género guion.")
    if any(x is not None and (isinstance(x, bool) or not isinstance(x, int) or x < 1) for x in (segundos, ppm)):
        raise ValueError("segundos y ppm deben ser enteros positivos.")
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
            obj = json.loads(bruto, object_pairs_hook=_sin_duplicados)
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
    guion = None
    if genero == "guion":  # desde aquí se revisa solo la voz; las acotaciones conservan su número de línea
        guion = leer_guion(normal)
        normal = texto = guion["voz"]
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
    if guion:
        final = final.rstrip("*_ ")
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
    if duplicadas and not guion:  # en un guion el estribillo es un recurso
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
    if peor >= 3 and genero not in ("chat", "correo", "minuta", "x", "guion"):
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
    if parrafos and not permitir_markdown and genero not in ("correo", "minuta", "comunicado", "x", "paper", "guion") and formato != "json":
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

    guion_meta = None
    if guion:
        prob_g, bloq_g, guion_meta = _revisar_escenario_guion(normal, guion, pauta, segundos, ppm or PPM_GUION)
        problemas.extend(prob_g)
        bloqueantes.extend(bloq_g)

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
        fidelidad = _fidelidad_guion(normal, pauta) if guion else revisar_fidelidad(
            normal, pauta, genero="reportaje" if datos else genero)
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
    if guion:  # la firma y su léxico se calibraron con prensa escrita; no sirven para voz
        aportes = []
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
    peso_firma = min(1.0, n_palabras / 200.0) if formato != "json" and not guion else 0.0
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
    if guion_meta is not None:
        resultado["guion"] = guion_meta
    if detector_h:
        resultado["detector_h"] = _medir_h(normal)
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
    g = r.get("guion")
    if g:
        objetivo = f" de {g['segundos_objetivo']} s pedidos" if g["segundos_objetivo"] else ""
        print(f"  Duración estimada: {g['segundos']:.0f} s{objetivo} · {g['palabras_habladas']} palabras habladas a {g['ppm']} por minuto"
              f" + {g['pausas']:g} s de pausas · la firma estadística no se aplica a guiones")
    print(f"  firma estadística {d['firma_estadistica']:+.0f} (prob. humano {r['prob_humano']:.2f}) · "
          f"clichés/estructura {d['cliches_y_estructura']:+.0f} · bloqueantes {d['bloqueantes']:+.0f}")
    print(f"  {r['palabras']} palabras · {r['oraciones']} oraciones · {r['parrafos']} párrafos")
    if "detector_h" in r:
        print("  " + mensaje_h(r["detector_h"]))
    largo = {True: "cumple", False: "fuera de rango", None: "sin rango"}[r["cumple_largo"]]
    print(f"  Fidelidad: {r['estado_fidelidad']} · largo literal: {largo}")
    if r["palabras_capas"]:
        print("  Palabras por pieza · " + " · ".join(f"{k} {n}" for k, n in r["palabras_capas"].items()))
    for alerta in r["alertas_fidelidad"]:
        print(f"  - [{alerta['capa']}] {alerta.get('fragmento', '')} → {alerta['consejo']}")
        if alerta.get("fuente"):
            print(f"    Fuente · {alerta['fuente']}")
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
    p.add_argument("--genero", default="auto", choices=["auto", "noticia", "columna", "editorial", "reportaje", "reportaje_datos", "correo", "reescritura", "chat", "linkedin", "minuta", "comunicado", "x", "paper", "guion"])
    p.add_argument("--palabras", type=int, help="Largo pedido; acepta ±10 %%")
    p.add_argument("--min", type=int, dest="minimo")
    p.add_argument("--max", type=int, dest="maximo")
    p.add_argument("--min-resumen", type=int, help="Mínimo explícito de palabras del resumen en reportaje_datos")
    p.add_argument("--max-resumen", type=int, help="Máximo explícito de palabras del resumen en reportaje_datos")
    p.add_argument("--max-chars-post", type=int, default=None, help="Máximo de caracteres por post (por defecto 280 en --genero x)")
    p.add_argument("--segundos", type=int, help="Duración pedida del video (solo --genero guion)")
    p.add_argument("--ppm", type=int, help=f"Palabras habladas por minuto en guion (por defecto {PPM_GUION})")
    p.add_argument("--solo-voz", action="store_true", help="Imprime solo el texto hablado del guion, sin revisar")
    p.add_argument("--pauta", help="Archivo con la pauta o el encargo, para revisar cifras y citas")
    p.add_argument("--evidencia", help="JSON con hechos, fuente y reglas por capa")
    p.add_argument("--capas", help="JSON con titulo, bajada, grafico o resumen")
    p.add_argument("--formato", choices=["prosa", "json"], default="prosa")
    p.add_argument("--permitir-markdown", action="store_true", help="Si el encargo pidió títulos o listas")
    p.add_argument("--umbral", type=int)
    p.add_argument("--json", action="store_true", help="Salida JSON para agentes")
    p.add_argument("--sin-h", action="store_true", help="Omitir la señal local experimental H")
    p.add_argument("--detalle", action="store_true", help="Muestra todos los rasgos medidos")
    a = p.parse_args(argv)
    texto = sys.stdin.read() if a.archivo == "-" else open(a.archivo, encoding="utf-8").read()
    if a.solo_voz:
        voz = leer_guion(unicodedata.normalize("NFC", texto))["voz"]
        print(re.sub(r"\n{3,}", "\n\n", voz).strip())
        return 0
    minimo, maximo = a.minimo, a.maximo
    if a.palabras:
        minimo = minimo or int(a.palabras * 0.9)
        maximo = maximo or int(math.ceil(a.palabras * 1.1))
    pauta = open(a.pauta, encoding="utf-8").read() if a.pauta else None
    def objeto(ruta):
        if ruta is None:
            return None
        with open(ruta, encoding="utf-8") as archivo:
            valor = json.load(archivo, object_pairs_hook=_sin_duplicados)
        if not isinstance(valor, dict):
            raise ValueError(f"{ruta} debe contener un objeto JSON")
        return valor

    try:
        r = revisar(texto, genero=a.genero, min_palabras=minimo, max_palabras=maximo, pauta=pauta,
                    permitir_markdown=a.permitir_markdown, formato=a.formato if a.formato == "json" else None,
                    umbral=a.umbral, max_chars_post=a.max_chars_post, evidencia=objeto(a.evidencia),
                    capas=objeto(a.capas), min_resumen=a.min_resumen, max_resumen=a.max_resumen,
                    segundos=a.segundos, ppm=a.ppm, detector_h=not a.sin_h)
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
