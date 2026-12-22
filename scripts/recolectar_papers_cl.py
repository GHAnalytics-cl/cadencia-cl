#!/usr/bin/env python3
"""Recolector y radiografía estilométrica de papers académicos chilenos pre-2023.

Descarga artículos académicos chilenos en español estrictamente anteriores a noviembre
de 2022 (``<= 2022-10-31``) desde portales OJS de acceso abierto de revistas chilenas
indexadas (mayoritariamente en SciELO Chile / WoS / Scopus), guarda los textos crudos y
limpios en ``datos/papers_cl/`` (ignorado en Git) y genera:

* ``docs/radiografia-papers-cl.json`` — distribución completa (media, mediana, desv,
  p10, p25, p75, p90) para todos los rasgos de ``revisar.py`` + vitalidad + rasgos
  académicos (``citas_autor_ano_100``, ``anglicismos_tecnicos_100``), desagregada en
  ``cuerpo`` vs ``abstract``, por revista y por disciplina, más ``perfil_genero_paper``
  listo para ``PERFILES_GENERO["paper"]`` y el listado empírico de términos técnicos en
  inglés observados en papers chilenos pre-2023.

Uso::

    PYTHONPATH=src uv run python \
        scripts/recolectar_papers_cl.py --meta-por-revista 36

    # Reanalizar los textos ya descargados en datos/papers_cl/ sin volver a descargar:
    PYTHONPATH=src uv run python \
        scripts/recolectar_papers_cl.py --solo-analizar
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
import numpy as np
from bs4 import BeautifulSoup

RAIZ = Path(__file__).resolve().parents[1]
RUTA_REVISOR = RAIZ / "skills/escritura-chilena-humana/scripts/revisar.py"
RUTA_RADIOGRAFIA_PRENSA = RAIZ / "docs/radiografia-corpus-cl.json"
DIR_DATOS = RAIZ / "datos/papers_cl"
RUTA_SALIDA_JSON = RAIZ / "docs/radiografia-papers-cl.json"

USER_AGENT = (
    "CadenciaCL-Research/1.0 "
    "(estilometria academica chilena pre-2023; acceso abierto OJS)"
)

# ---------------------------------------------------------------------------
# Catálogo de revistas académicas chilenas de acceso abierto (OJS)
# ---------------------------------------------------------------------------

REVISTAS = [
    {
        "clave": "rev_medica_chile",
        "nombre": "Revista Médica de Chile",
        "institucion": "Sociedad Médica de Santiago",
        "disciplina": "medicina",
        "indexacion": "SciELO/WoS/PubMed",
        "archive_urls": [
            "https://www.revistamedicadechile.cl/index.php/rmedica/issue/archive/6",
            "https://www.revistamedicadechile.cl/index.php/rmedica/issue/archive/7",
            "https://www.revistamedicadechile.cl/index.php/rmedica/issue/archive/8",
            "https://www.revistamedicadechile.cl/index.php/rmedica/issue/archive/9",
        ],
    },
    {
        "clave": "eure",
        "nombre": "EURE - Revista Latinoamericana de Estudios Urbano Regionales",
        "institucion": "Pontificia Universidad Católica de Chile",
        "disciplina": "urbanismo",
        "indexacion": "SciELO/WoS",
        "archive_urls": [
            "https://www.eure.cl/index.php/eure/issue/archive",
        ],
    },
    {
        "clave": "universum",
        "nombre": "Universum",
        "institucion": "Universidad de Talca",
        "disciplina": "humanidades",
        "indexacion": "SciELO/WoS",
        "archive_urls": [
            "https://universum.utalca.cl/index.php/universum/issue/archive",
        ],
    },
    {
        "clave": "rev_derecho_pucv",
        "nombre": "Revista de Derecho de la PUCV",
        "institucion": "Pontificia Universidad Católica de Valparaíso",
        "disciplina": "derecho",
        "indexacion": "SciELO/Scopus",
        "archive_urls": [
            "https://www.projurepucv.cl/index.php/rderecho/issue/archive",
        ],
    },
    {
        "clave": "rehj_pucv",
        "nombre": "Revista de Estudios Histórico-Jurídicos",
        "institucion": "Pontificia Universidad Católica de Valparaíso",
        "disciplina": "derecho",
        "indexacion": "SciELO/WoS",
        "archive_urls": [
            "https://rehj.cl/index.php/rehj/issue/archive",
        ],
    },
    {
        "clave": "ing_industrial_ubb",
        "nombre": "Revista Ingeniería Industrial",
        "institucion": "Universidad del Bío-Bío",
        "disciplina": "ingenieria",
        "indexacion": "Latindex/DOAJ",
        "archive_urls": [
            "https://revistas.ubiobio.cl/index.php/RI/es/issue/archive",
        ],
    },
    {
        "clave": "habitat_sust_ubb",
        "nombre": "Revista Hábitat Sustentable",
        "institucion": "Universidad del Bío-Bío",
        "disciplina": "ingenieria",
        "indexacion": "SciELO/Scopus",
        "archive_urls": [
            "https://revistas.ubiobio.cl/index.php/RHS/es/issue/archive",
        ],
    },
    {
        "clave": "perfiles_econ_uv",
        "nombre": "Perfiles Económicos",
        "institucion": "Universidad de Valparaíso",
        "disciplina": "economia",
        "indexacion": "Latindex/DOAJ",
        "archive_urls": [
            "https://revistas.uv.cl/index.php/Perfiles/issue/archive",
        ],
    },
    {
        "clave": "rev_gestion_pub_uv",
        "nombre": "Revista de Gestión Pública",
        "institucion": "Universidad de Valparaíso",
        "disciplina": "ciencia_politica",
        "indexacion": "Latindex/DOAJ",
        "archive_urls": [
            "https://revistas.uv.cl/index.php/rgp/issue/archive",
        ],
    },
    {
        "clave": "rev_biologia_uv",
        "nombre": "Revista de Biología Marina y Oceanografía",
        "institucion": "Universidad de Valparaíso",
        "disciplina": "ciencias_naturales",
        "indexacion": "SciELO/WoS",
        "archive_urls": [
            "https://revistas.uv.cl/index.php/rbmo/issue/archive",
        ],
    },
    {
        "clave": "cuhso_uct",
        "nombre": "CUHSO (Cultura-Hombre-Sociedad)",
        "institucion": "Universidad Católica de Temuco",
        "disciplina": "ciencias_sociales",
        "indexacion": "SciELO",
        "archive_urls": [
            "https://cuhso.uct.cl/index.php/CUHSO/es/issue/archive",
        ],
    },
]

# ---------------------------------------------------------------------------
# Rate-limiter cortés por host
# ---------------------------------------------------------------------------

_HOST_LOCKS: dict[str, threading.Lock] = defaultdict(threading.Lock)
_HOST_LAST: dict[str, float] = defaultdict(float)


def get_con_pausa(client: httpx.Client, url: str, min_delay: float = 0.20) -> httpx.Response:
    host = urlparse(url).netloc
    lock = _HOST_LOCKS[host]
    with lock:
        ahora = time.monotonic()
        espera = min_delay - (ahora - _HOST_LAST[host])
        if espera > 0:
            time.sleep(espera)
        _HOST_LAST[host] = time.monotonic()
    return client.get(url)


# ---------------------------------------------------------------------------
# Filtros de fecha, idioma y tipo de documento
# ---------------------------------------------------------------------------

_MESES_PRE_NOV = re.compile(
    r"\b(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|"
    r"ene|feb|mar|abr|may|jun|jul|ago|sep|oct)\b",
    re.I,
)
_MESES_POST_OCT = re.compile(r"\b(?:noviembre|diciembre|nov|dic)\b", re.I)

_RE_SECCION_EXCLUIDA = re.compile(
    r"\b(?:editorial|reseña|resena|recensi[oó]n|carta(?:s)?\s+al\s+editor|fe\s+de\s+errata|"
    r"erratum|in\s+memoriam|obituario|pr[oó]logo|presentaci[oó]n|entrevista|cr[oó]nica|"
    r"comentario\s+bibliogr[aá]fico|nota\s+editorial|noticia|homenaje|libro\s+de\s+res[uú]menes|"
    r"congreso|anexo|suplemento|normas\s+editoriales|instrucciones\s+a\s+los\s+autores|"
    r"evaluadores|revisores|comit[eé]|book\s+review|review\s+article)\b",
    re.I,
)


def parsear_fecha_estricta(fecha_str: str | None, issue_label: str = "") -> str | None:
    """Devuelve fecha ISO YYYY-MM-DD solo si es estrictamente pre-2022-11 (2014..2022-10-31)."""
    if fecha_str:
        s = fecha_str.strip().replace("/", "-")
        m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", s)
        if m:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            iso = f"{y:04d}-{mo:02d}-{d:02d}"
            if "2014-01-01" <= iso <= "2022-10-31":
                return iso
            return None
        m = re.match(r"^(\d{4})-(\d{1,2})$", s)
        if m:
            y, mo = int(m.group(1)), int(m.group(2))
            iso = f"{y:04d}-{mo:02d}-01"
            if "2014-01-01" <= iso <= "2022-10-31":
                return iso
            return None
        m = re.match(r"^(\d{4})$", s)
        if m:
            y = int(m.group(1))
            if 2014 <= y <= 2021:
                return f"{y:04d}-06-01"
            if y == 2022:
                # Solo aceptar año 2022 sin mes si el label del número confirma pre-noviembre
                if _MESES_PRE_NOV.search(issue_label) and not _MESES_POST_OCT.search(issue_label):
                    return "2022-06-01"
                if re.search(r"(?:n[uú]m\.?|n°|n\.)\s*1\b|vol\.?\s*1\b", issue_label, re.I):
                    return "2022-06-01"
                return None
            return None
    # Fallback al label del número si no hay meta date
    m = re.search(r"\b(201[4-9]|202[0-1])\b", issue_label)
    if m:
        return f"{m.group(1)}-06-01"
    if re.search(r"\b2022\b", issue_label) and _MESES_PRE_NOV.search(issue_label) and not _MESES_POST_OCT.search(issue_label):
        return "2022-06-01"
    return None


def issue_es_candidato(label: str) -> bool:
    """Filtro rápido sobre el título del número en el archivo OJS."""
    if _RE_SECCION_EXCLUIDA.search(label):
        return False
    m = re.search(r"\b(20\d{2})\b", label)
    if not m:
        return False
    y = int(m.group(1))
    if y < 2014 or y > 2022:
        return False
    if y == 2022 and _MESES_POST_OCT.search(label):
        return False
    return True


_STOP_ES = frozenset(
    "de la el en que los las del se por con una un para su al lo como mas pero sus le ya o fue "
    "este entre cuando muy sin sobre tambien me hasta hay donde quien desde todo nos durante "
    "uno les ni contra otros ese eso ante ellos e esto mi antes algunos que unos yo otro otras".split()
)
_STOP_EN = frozenset(
    "the of and in to that is for with on are as by this be from at which or have an was were "
    "their has been we can also these such into between through more than".split()
)
_STOP_PT = frozenset(
    "nao uma dos das sao como mais pela pelo com para tambem entre sobre atraves alem foram "
    "desta deste assim ainda pode atraves trabalho estudo pesquisa analise".split()
)


def es_espanol(texto: str, min_palabras: int = 30) -> bool:
    toks = re.findall(r"[a-záéíóúñü]+", texto.lower())
    if len(toks) < min_palabras:
        return False
    n = len(toks)
    es = sum(1 for t in toks if t in _STOP_ES) / n
    en = sum(1 for t in toks if t in _STOP_EN) / n
    pt = sum(1 for t in toks if t in _STOP_PT) / n
    return es >= 0.14 and en <= 0.025 and pt <= 0.04


# ---------------------------------------------------------------------------
# Extracción y limpieza quirúrgica de PDF académico
# ---------------------------------------------------------------------------

def extraer_texto_pdf(pdf_bytes: bytes) -> str:
    if not pdf_bytes or pdf_bytes[:4] != b"%PDF":
        return ""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
        tf.write(pdf_bytes)
        ruta = tf.name
    try:
        out = subprocess.check_output(
            ["pdftotext", "-nopgbrk", ruta, "-"],
            stderr=subprocess.DEVNULL,
            timeout=25,
        )
        return out.decode("utf-8", errors="ignore")
    except Exception:
        return ""
    finally:
        try:
            os.unlink(ruta)
        except OSError:
            pass


_RE_CORTE_FINAL = re.compile(
    r"^\s*(?:(?:\d{1,2}|[IVX]{1,4})\.?\s*)?"
    r"(?:referencias(?:\s+bibliogr[aá]ficas)?|bibliograf[ií]a|literatura\s+citada|"
    r"fuentes\s+(?:citadas|bibliogr[aá]ficas|consultadas)|obras\s+citadas|"
    r"referencias\s+y\s+fuentes|referencias\s+citadas|references)\s*:?\s*$",
    re.I,
)
_RE_CORTE_POST_CUERPO = re.compile(
    r"^\s*(?:agradecimientos?|financiamiento|conflicto(?:s)?\s+de\s+inter[eé]s(?:es)?|"
    r"anexo(?:s)?|ap[eé]ndice(?:s)?|notas?\s+biogr[aá]ficas?|sobre\s+l[oa]s\s+autores?|"
    r"contribuci[oó]n\s+de\s+l[oa]s\s+autores?|disponibilidad\s+de\s+datos|"
    r"correspondencia\s+a\s*:|licencia\s+de\s+este\s+art[ií]culo)\b.*$",
    re.I,
)
_RE_INICIO_CUERPO = re.compile(
    r"^\s*(?:(?:1(?:\.0?)?|I)\.?\s+)?"
    r"(?:introducci[oó]n|antecedentes|planteamiento\s+del\s+problema|presentaci[oó]n|"
    r"marco\s+te[oó]rico|contexto|problema\s+de\s+investigaci[oó]n)\s*:?\s*$",
    re.I,
)
_RE_FIN_FRONTMATTER = re.compile(
    r"^\s*(?:palabras\s+clave|key\s*words|c[oó]digos?\s+jel|jel\s+classification|"
    r"clasificaci[oó]n\s+jel|recibido|aceptado|fecha\s+de\s+recepci[oó]n|"
    r"c[oó]mo\s+citar)\s*[:.]?",
    re.I,
)
_RE_RESUMEN_HDR = re.compile(r"^\s*(?:resumen|sumario)\s*:?\s*$", re.I)
_RE_ABSTRACT_HDR = re.compile(r"^\s*(?:abstract|summary|resumo)\s*:?\s*$", re.I)

_RE_HEADER_EDITORIAL = re.compile(
    r"(?:^\s*\d{1,4}\s*$|"
    r"rev\s+med\s+chile\s+\d{4}|"
    r"vol\.?\s*\d+\s*[|·•,]\s*n[°ºo.]?\s*\d+|"
    r"e-?issn\s*:?\s*\d{4}-?\d{3}[\dx]|"
    r"\bissn\s*:?\s*\d{4}-?\d{3}[\dx]|"
    r"^\s*https?://(?:dx\.)?doi\.org/|"
    r"^\s*doi\s*:?\s*10\.|"
    r"©\s*eure|universum\s*[·•]|perfiles\s+econ[oó]micos\s+n|"
    r"revista\s+de\s+(?:derecho|gesti[oó]n|biolog[ií]a|estudios\s+hist)|"
    r"revista\s+ingenier[ií]a\s+industrial|h[aá]bitat\s+sustentable|"
    r"creative\s+commons|atribuci[oó]n\s+compartir\s+igual|"
    r"^\s*recibido\s*:?\s*\d|^\s*aprobado\s*:?\s*\d|^\s*aceptado\s*:?\s*\d|"
    r"^\s*art[ií]culo\s+de\s+investigaci[oó]n\s*$|^\s*art[ií]culo\s+original\s*$|"
    r"^\s*pp\.\s*\d+\s*[-–]\s*\d+\s*$|"
    r"^\s*_{5,}\s*$|^\s*-{5,}\s*$)",
    re.I,
)

_RE_CAPTION_TABLA = re.compile(
    r"^\s*(?:tabla|cuadro|figura|fig\.|gr[aá]fico|mapa|imagen|esquema|diagrama|"
    r"fuente|elaboraci[oó]n|nota\s+de\s+la\s+tabla)\s*(?:n[°º.]?\s*)?\d*\s*[:.\-–]?",
    re.I,
)

_RE_SUBTITULO_SECCION = re.compile(
    r"^\s*(?:(?:\d{1,2}(?:\.\d{1,2}){0,2}|[IVX]{1,4})\.?\s+)?[A-ZÁÉÍÓÚÑ][^\n.!?]{2,75}$"
)


def _normalizar_espacios_linea(s: str) -> str:
    s = unicodedata.normalize("NFC", s)
    s = s.replace("\u00ad", "").replace("\ufb01", "fi").replace("\ufb02", "fl")
    s = s.replace("\u00a0", " ").replace("\u200b", "")
    s = re.sub(r"[ \t]+", " ", s).strip()
    return s


def limpiar_abstract(texto: str) -> str:
    if not texto:
        return ""
    t = unicodedata.normalize("NFC", texto)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"^\s*(?:resumen|sumario)\s*[:.-]?\s*", "", t, flags=re.I)
    t = re.split(r"\b(?:palabras\s+clave|keywords?|c[oó]digos?\s+jel)\s*:", t, maxsplit=1, flags=re.I)[0]
    t = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _es_ruido_tabular(par: str) -> bool:
    """Detecta bloques que provienen de tablas rotas, matrices numéricas o fórmulas."""
    if len(par) < 40:
        return True
    toks = par.split()
    if len(toks) < 12:
        return True
    # Proporción excesiva de tokens numéricos o muy cortos (celdas de tabla)
    n_num = sum(1 for t in toks if re.search(r"\d", t))
    n_cortos = sum(1 for t in toks if len(t) <= 2)
    if n_num / len(toks) > 0.35:
        return True
    if (n_num + n_cortos) / len(toks) > 0.65:
        return True
    # Símbolos de tabla/fórmula
    n_simb = len(re.findall(r"[=<>±∑√∫•▪|*_\\^]", par))
    if n_simb / max(len(par), 1) > 0.03:
        return True
    # Sin verbos/artículos españoles suficientes -> tabla o cita bibliográfica suelta
    es_hits = sum(1 for t in toks if t.lower().strip(".,;:()") in _STOP_ES)
    if es_hits / len(toks) < 0.12:
        return True
    # Nota al pie o entrada bibliográfica suelta (ej. "12 Pérez, J. (2018). Editorial...")
    if re.match(r"^\d{1,3}\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+,\s+[A-Z]\.", par):
        return True
    # Demasiados puntos/comas respecto a palabras (listas de autores/referencias)
    if par.count(".") / len(toks) > 0.18 and len(toks) < 45:
        return True
    return False


def limpiar_pdf_academico(bruto: str, abstract_meta: str = "") -> tuple[str, str]:
    """Separa y limpia (abstract_es, cuerpo_es) a partir del texto crudo de pdftotext."""
    if not bruto or len(bruto) < 1500:
        return limpiar_abstract(abstract_meta), ""

    texto = unicodedata.normalize("NFC", bruto)
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    # Unir palabras partidas por guion al final de línea
    texto = re.sub(r"([A-Za-zÁÉÍÓÚÑáéíóúñ])-\n([a-záéíóúñ])", r"\1\2", texto)

    lineas_raw = [_normalizar_espacios_linea(l) for l in texto.split("\n")]

    # Detectar encabezados/pies repetidos (>=3 veces y <=90 chars)
    conteo_lineas = Counter(l for l in lineas_raw if 4 <= len(l) <= 95)
    repetidas = {l for l, c in conteo_lineas.items() if c >= 3}

    lineas = []
    for l in lineas_raw:
        if not l:
            lineas.append("")
            continue
        if l in repetidas or _RE_HEADER_EDITORIAL.search(l):
            continue
        # Líneas espaciadas tipo "C O N D U C T A  Y  D E S E M P E Ñ O"
        if len(l) >= 15 and re.fullmatch(r"(?:[A-ZÁÉÍÓÚÑ]\s+){5,}[A-ZÁÉÍÓÚÑ]?", l):
            continue
        lineas.append(l)

    n_lineas = len(lineas)
    if n_lineas < 40:
        return limpiar_abstract(abstract_meta), ""

    # 1. Cortar referencias bibliográficas y anexos al final (solo a partir del 50 % del paper)
    idx_fin = n_lineas
    for i in range(int(n_lineas * 0.50), n_lineas):
        if _RE_CORTE_FINAL.match(lineas[i]):
            idx_fin = i
            break
    # También cortar Agradecimientos / Conflicto de intereses si aparecen después del 75 %
    for i in range(int(idx_fin * 0.78), idx_fin):
        if _RE_CORTE_POST_CUERPO.match(lineas[i]):
            idx_fin = i
            break
    lineas = lineas[:idx_fin]

    # 2. Extraer Resumen desde PDF si el metadato HTML no trae resumen español válido
    abstract_es = limpiar_abstract(abstract_meta)
    if not es_espanol(abstract_es, min_palabras=35):
        abstract_es = ""
        res_ini = None
        for i in range(min(120, len(lineas))):
            if _RE_RESUMEN_HDR.match(lineas[i]) or re.match(r"^\s*resumen\s*:", lineas[i], re.I):
                res_ini = i
                break
        if res_ini is not None:
            buf = []
            primera = re.sub(r"^\s*resumen\s*:?\s*", "", lineas[res_ini], flags=re.I).strip()
            if primera:
                buf.append(primera)
            for j in range(res_ini + 1, min(res_ini + 45, len(lineas))):
                lj = lineas[j]
                if _RE_FIN_FRONTMATTER.match(lj) or _RE_ABSTRACT_HDR.match(lj) or _RE_INICIO_CUERPO.match(lj):
                    break
                if lj:
                    buf.append(lj)
            cand = re.sub(r"\s+", " ", " ".join(buf)).strip()
            if es_espanol(cand, min_palabras=35) and len(cand.split()) <= 500:
                abstract_es = cand

    # 3. Ubicar inicio del cuerpo (después de Resumen / Abstract / Keywords / afiliaciones)
    idx_ini = 0
    limite_busq = min(int(len(lineas) * 0.35), 220)
    # Prioridad 1: encabezado explícito de Introducción / Antecedentes
    for i in range(limite_busq):
        if _RE_INICIO_CUERPO.match(lineas[i]):
            idx_ini = i + 1
            break
    # Prioridad 2: después de última línea de Palabras clave / Keywords / Abstract
    if idx_ini == 0:
        ultimo_fm = 0
        for i in range(limite_busq):
            if _RE_FIN_FRONTMATTER.match(lineas[i]) or _RE_ABSTRACT_HDR.match(lineas[i]):
                ultimo_fm = i
        if ultimo_fm > 0:
            # Saltar el bloque inmediato tras Keywords/Abstract hasta la próxima línea en blanco
            j = ultimo_fm + 1
            while j < limite_busq and lineas[j]:
                j += 1
            idx_ini = j

    cuerpo_lineas = lineas[idx_ini:]

    # 4. Reconstruir párrafos a partir de las líneas de cuerpo
    parrafos_raw: list[str] = []
    actual: list[str] = []
    # Mediana de largo de línea de prosa para detectar quiebres implícitos de párrafo
    largos_l = [len(l) for l in cuerpo_lineas if len(l) >= 35]
    med_l = float(np.median(largos_l)) if largos_l else 75.0

    def cerrar_actual():
        if actual:
            parrafos_raw.append(" ".join(actual))
            actual.clear()

    saltando_caption = False
    for l in cuerpo_lineas:
        if not l:
            cerrar_actual()
            saltando_caption = False
            continue
        if saltando_caption:
            # Los pies de tabla/figura suelen durar hasta la línea en blanco
            if len(l) > 95 and l[-1:] in ".!?" and not _RE_CAPTION_TABLA.match(l):
                saltando_caption = False
            else:
                continue
        if _RE_CAPTION_TABLA.match(l):
            cerrar_actual()
            saltando_caption = True
            continue
        # Subtítulo suelto de sección (ej. "2. Metodología", "Resultados y discusión")
        if (
            not actual
            and len(l.split()) <= 11
            and l[-1:] not in ".!?,;:"
            and _RE_SUBTITULO_SECCION.match(l)
        ):
            continue
        # Quiebre implícito si la línea anterior terminó una oración y era claramente más corta
        if (
            actual
            and actual[-1][-1:] in ".!?»\"”)"
            and len(actual[-1]) < med_l * 0.78
            and l[0:1].isupper()
        ):
            cerrar_actual()
        actual.append(l)
    cerrar_actual()

    # 5. Filtrar párrafos que sean tablas rotas, bloques en inglés (abstract rezagado) o ruido
    parrafos_limpios = []
    for p in parrafos_raw:
        # Limpiar URLs sueltas y emails
        p = re.sub(r"https?://\S+|www\.\S+|\S+@\S+\.\S+", "", p)
        p = re.sub(r"\s+", " ", p).strip()
        if not p:
            continue
        if _es_ruido_tabular(p):
            continue
        # Descartar bloques enteros en inglés (p. ej. Abstract que quedó tras el punto de corte)
        if not es_espanol(p, min_palabras=12):
            continue
        # Descartar subtítulos cortos sin verbo ni cierre
        if len(p.split()) < 15 and p[-1:] not in ".!?»\"”)":
            continue
        parrafos_limpios.append(p)

    # Descartar últimos párrafos truncos o sin cierre oracional
    while parrafos_limpios and parrafos_limpios[-1][-1:] not in ".!?…»\"”)":
        parrafos_limpios.pop()

    cuerpo = "\n\n".join(parrafos_limpios)
    return abstract_es, cuerpo


# ---------------------------------------------------------------------------
# Recolección OJS por archivo de números
# ---------------------------------------------------------------------------

def listar_articulos_revista(client: httpx.Client, rev: dict, max_candidatos: int = 90) -> list[dict]:
    """Recorre los números 2014..2022-10 de una revista OJS y devuelve URLs de artículos."""
    issues: list[tuple[str, str]] = []
    vistos_iss = set()
    for arch_url in rev["archive_urls"]:
        try:
            r = get_con_pausa(client, arch_url, min_delay=0.15)
            if r.status_code != 200:
                continue
        except Exception:
            continue
        soup = BeautifulSoup(r.text, "lxml")
        for a in soup.select('a[href*="issue/view"]'):
            href = urljoin(arch_url, a.get("href", ""))
            # Evitar enlaces a galeras de número completo
            if re.search(r"/issue/view/\d+/\d+", href):
                continue
            label = a.get_text(" ", strip=True)
            if not label:
                # Intentar tomar texto del bloque contenedor cercano
                parent = a.find_parent(["div", "li", "article", "h2", "h3"])
                label = parent.get_text(" ", strip=True)[:100] if parent else ""
            if href in vistos_iss or not issue_es_candidato(label):
                continue
            vistos_iss.add(href)
            issues.append((label, href))

    candidatos: list[dict] = []
    vistos_art = set()
    for label, iss_url in issues:
        if len(candidatos) >= max_candidatos:
            break
        try:
            r = get_con_pausa(client, iss_url, min_delay=0.15)
            if r.status_code != 200:
                continue
        except Exception:
            continue
        soup = BeautifulSoup(r.text, "lxml")
        for a in soup.select('a[href*="article/view"]'):
            href = urljoin(iss_url, a.get("href", ""))
            if "/article/view/" not in href:
                continue
            tail = href.split("/article/view/", 1)[1].strip("/")
            # Solo página principal del artículo (sin ID de galera)
            if "/" in tail:
                continue
            titulo = a.get_text(" ", strip=True)
            if len(titulo) < 18 or _RE_SECCION_EXCLUIDA.search(titulo):
                continue
            # Revisar si la sección del TOC es Editorial / Reseñas / Cartas
            sec = a.find_parent(["div", "section"])
            if sec:
                h_sec = sec.find_previous(["h2", "h3", "h4"])
                if h_sec and _RE_SECCION_EXCLUIDA.search(h_sec.get_text(" ", strip=True)):
                    continue
            if href in vistos_art:
                continue
            vistos_art.add(href)
            candidatos.append({
                "revista_clave": rev["clave"],
                "revista_nombre": rev["nombre"],
                "institucion": rev["institucion"],
                "disciplina": rev["disciplina"],
                "indexacion": rev["indexacion"],
                "issue_label": label,
                "art_url": href,
                "titulo_toc": titulo,
            })
            if len(candidatos) >= max_candidatos:
                break
    return candidatos


def descargar_y_limpiar_articulo(client: httpx.Client, cand: dict) -> dict | None:
    """Descarga metadatos + PDF de un artículo OJS y devuelve registro limpio o None."""
    try:
        r = get_con_pausa(client, cand["art_url"], min_delay=0.18)
        if r.status_code != 200:
            return None
    except Exception:
        return None

    soup = BeautifulSoup(r.text, "lxml")

    def meta_vals(names: tuple[str, ...]) -> list[str]:
        vals = []
        for n in names:
            for m in soup.select(f'meta[name="{n}"]'):
                c = (m.get("content") or "").strip()
                if c:
                    vals.append(c)
        return vals

    fechas = meta_vals(("citation_publication_date", "citation_date", "DC.Date.issued"))
    fecha_iso = None
    for f in fechas:
        fecha_iso = parsear_fecha_estricta(f, cand["issue_label"])
        if fecha_iso:
            break
    if not fecha_iso:
        # Si la meta tenía fecha explícita >= 2022-11, rechazar estrictamente
        if fechas:
            return None
        fecha_iso = parsear_fecha_estricta(None, cand["issue_label"])
    if not fecha_iso:
        return None

    langs = meta_vals(("citation_language", "DC.Language"))
    if langs and not any(l.lower().startswith(("es", "spa")) for l in langs):
        return None

    sec_vals = meta_vals(("citation_section", "DC.Type.articleType"))
    if any(_RE_SECCION_EXCLUIDA.search(s) for s in sec_vals):
        return None

    titulo = (meta_vals(("citation_title", "DC.Title")) or [cand["titulo_toc"]])[0]
    if _RE_SECCION_EXCLUIDA.search(titulo):
        return None

    # Elegir la descripción en español entre las meta DC.Description
    descs = meta_vals(("DC.Description", "citation_abstract"))
    abstract_meta = ""
    for d in descs:
        if es_espanol(d, min_palabras=30):
            abstract_meta = d
            break

    pdf_urls = meta_vals(("citation_pdf_url",))
    if not pdf_urls:
        # Fallback: buscar enlace PDF en la página
        for a in soup.select('a[href*="article/view"], a[href*="article/download"]'):
            txt = a.get_text(" ", strip=True).lower()
            if "pdf" in txt:
                u = urljoin(cand["art_url"], a.get("href", ""))
                pdf_urls.append(u.replace("/article/view/", "/article/download/"))
                break
    if not pdf_urls:
        return None

    # Descargar el primer PDF válido
    texto_pdf = ""
    pdf_usado = ""
    for pu in pdf_urls[:2]:
        try:
            rp = get_con_pausa(client, pu, min_delay=0.18)
            if rp.status_code == 200 and rp.content[:4] == b"%PDF" and len(rp.content) < 15_000_000:
                texto_pdf = extraer_texto_pdf(rp.content)
                if len(texto_pdf) >= 3000:
                    pdf_usado = pu
                    break
        except Exception:
            continue

    if not texto_pdf:
        return None

    abstract_es, cuerpo_es = limpiar_pdf_academico(texto_pdf, abstract_meta=abstract_meta)
    palabras_cuerpo = len(cuerpo_es.split())
    if palabras_cuerpo < 900 or palabras_cuerpo > 16000:
        return None
    if not es_espanol(cuerpo_es, min_palabras=200):
        return None

    doi = (meta_vals(("citation_doi", "DC.Identifier.DOI")) or [""])[0]
    art_id = re.sub(r"[^a-zA-Z0-9_-]+", "_", cand["art_url"].split("/article/view/")[-1]).strip("_")

    return {
        "id": f"{cand['revista_clave']}__{art_id}",
        "revista_clave": cand["revista_clave"],
        "revista": cand["revista_nombre"],
        "institucion": cand["institucion"],
        "disciplina": cand["disciplina"],
        "indexacion": cand["indexacion"],
        "fecha": fecha_iso,
        "issue": cand["issue_label"],
        "titulo": titulo,
        "doi": doi,
        "url": cand["art_url"],
        "pdf_url": pdf_usado,
        "abstract": abstract_es,
        "cuerpo": cuerpo_es,
        "palabras_abstract": len(abstract_es.split()) if abstract_es else 0,
        "palabras_cuerpo": palabras_cuerpo,
    }


def recolectar_revista(rev: dict, meta: int) -> list[dict]:
    """Recolecta hasta ``meta`` artículos limpios de una revista."""
    dir_rev = DIR_DATOS / rev["clave"]
    dir_rev.mkdir(parents=True, exist_ok=True)
    existentes = {}
    for p in sorted(dir_rev.glob("*.json")):
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
            existentes[rec["url"]] = rec
        except Exception:
            pass
    if len(existentes) >= meta:
        print(f"  [{rev['clave']}] ya tenía {len(existentes)} artículos en caché")
        return list(existentes.values())[:meta]

    resultados = list(existentes.values())
    with httpx.Client(
        timeout=25,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        candidatos = listar_articulos_revista(client, rev, max_candidatos=max(meta * 3, 95))
        print(f"  [{rev['clave']}] {len(candidatos)} candidatos pre-2023 encontrados (caché={len(resultados)})")
        for cand in candidatos:
            if len(resultados) >= meta:
                break
            if cand["art_url"] in existentes:
                continue
            rec = descargar_y_limpiar_articulo(client, cand)
            if rec:
                out_path = dir_rev / f"{rec['id']}.json"
                out_path.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
                resultados.append(rec)
                existentes[rec["url"]] = rec
    print(f"  [{rev['clave']}] DONE -> {len(resultados)} artículos limpios")
    return resultados


# ---------------------------------------------------------------------------
# Estilometría (réplica exacta de revisar.py + radiografia_corpus.py + académicos)
# ---------------------------------------------------------------------------

_RE_COPULA = re.compile(
    r"\b(?:es|son|fue|fueron|era|eran|sera|seran|seria|serian|sea|sean|"
    r"esta|estan|estuvo|estaba|estaban|resulta|resultan|parece|parecen|"
    r"constituye|constituyen|representa|representan)\b"
)
_RE_VERBO_ACCION = re.compile(
    r"\b[a-zñ]{3,}(?:aron|ieron|aban|ian|emos|imos|ando|iendo)\b|"
    r"\b(?:dijo|explico|señalo|afirmo|nego|pidio|exigio|anuncio|aprobo|rechazo|"
    r"cerro|abrio|subio|bajo|cayo|crecio|perdio|gano|pago|cobro|entro|salio|"
    r"llego|volvio|quedo|dejo|puso|hizo|dio|vio|trajo|llevo|tomo|paso|cambio|"
    r"creo|lanzo|firmo|voto|ordeno|decidio|resolvio|detecto|informo|agrego|"
    r"advirtio|sostuvo|planteo|propuso|critico|denuncio|acuso|condeno|multo|"
    r"construyo|reparo|instalo|entrego|financio|redujo|aumento|recorto)\b"
)
_RE_ANCLA_CONCRETA = re.compile(
    r"\b(?:\d+(?:[.,]\d+)*|lunes|martes|miercoles|jueves|viernes|sabado|domingo|"
    r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|"
    r"pesos|millones|uf|metros|kilometros|horas|minutos|por ciento)\b"
)

# Citas autor-año (APA/Harvard):
# 1) Parentéticas: (Pérez, 2019), (Pérez y Soto, 2018; Gómez et al., 2020, p. 45)
_RE_CITA_PAREN_BLOQUE = re.compile(
    r"\(([^()]{4,220})\)"
)
_RE_CITA_PAREN_ITEM = re.compile(
    r"[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñü\-'’\.]+(?:\s+(?:de|del|la|y|&|et\s+al\.?|[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñü\-'’\.]+)){0,6}"
    r",?\s+(?:19|20)\d{2}[a-z]?\b"
)
# 2) Narrativas: Pérez (2019), Pérez et al. (2020), Pérez y Soto (2018)
_RE_CITA_NARRATIVA = re.compile(
    r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñü\-]+(?:\s+(?:et\s+al\.?|y\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñü\-]+|&\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñü\-]+))?"
    r"\s*\((?:19|20)\d{2}[a-z]?(?:\s*,\s*pp?\.?\s*\d+(?:\s*[-–]\s*\d+)?)?\)"
)
# Citas numéricas estilo Vancouver/IEEE: [1], [1,2], [1-4]
_RE_CITA_NUMERICA = re.compile(r"\[\s*\d{1,3}(?:\s*[,;\-–]\s*\d{1,3})*\s*\]")

# Vocabulario de términos técnicos / anglicismos legítimos en academia chilena
ANGLICISMOS_TECNICOS_CURADOS = frozenset({
    # Computación / datos / estadística / ingeniería
    "software", "hardware", "online", "offline", "dataset", "datasets", "database",
    "framework", "frameworks", "benchmark", "benchmarking", "bootstrap", "bootstrapping",
    "cluster", "clusters", "clustering", "input", "inputs", "output", "outputs",
    "outlier", "outliers", "dummy", "dummies", "logit", "probit", "tobit", "anova",
    "manova", "ancova", "bootstrap", "kernel", "spline", "splines", "box-plot", "boxplot",
    "scatterplot", "p-value", "pvalue", "odds", "cutoff", "cut-off", "baseline", "endpoint",
    "endpoints", "outcome", "outcomes", "score", "scores", "scoring", "ranking", "rankings",
    "rating", "ratings", "sample", "sampling", "bias", "proxy", "proxies", "panel",
    "pipeline", "pipelines", "workflow", "workflows", "algorithm", "machine", "learning",
    "deep", "random", "forest", "boosting", "bagging", "overfitting", "underfitting",
    "gradient", "backpropagation", "neural", "embedding", "embeddings", "token", "tokens",
    "prompt", "prompts", "cloud", "big", "blockchain", "iot", "api", "apis", "sdk", "cli",
    "gui", "sql", "nosql", "json", "xml", "csv", "html", "css", "url", "urls", "web",
    "website", "websites", "app", "apps", "email", "e-mail", "emails", "link", "links",
    "click", "clicks", "script", "scripts", "server", "servers", "router", "wifi", "wi-fi",
    "bluetooth", "gps", "gis", "lidar", "radar", "laser", "led", "pixel", "pixels",
    "mesh", "grid", "grids", "node", "nodes", "buffer", "offset", "layout", "bim", "cad",
    "fem", "cfd", "spss", "stata", "matlab", "python", "arcgis", "qgis", "autocad",
    "open", "source", "opensource", "plugin", "plugins", "plug-in", "streaming", "podcast",
    "e-learning", "e-commerce", "crowdfunding", "crowdsourcing", "hashtag", "hashtags",
    "blog", "blogs", "post", "posts", "tweet", "tweets", "chat", "wiki", "fake", "news",
    "fact-checking", "paywall", "troll", "trolls", "influencer", "influencers",
    # Economía / gestión / política pública / urbanismo
    "shock", "shocks", "spillover", "spillovers", "trade-off", "tradeoff", "tradeoffs",
    "startup", "startups", "start-up", "stakeholder", "stakeholders", "governance",
    "branding", "marketing", "stock", "stocks", "holding", "holdings", "default",
    "spread", "spreads", "leasing", "factoring", "franchising", "outsourcing",
    "downsizing", "networking", "coworking", "retail", "commodity", "commodities",
    "boom", "crash", "dumping", "trademark", "copyright", "know-how", "performance",
    "feedback", "insight", "insights", "mindset", "engagement", "turnover", "compliance",
    "benchmark", "roadmap", "budget", "target", "targets", "gap", "gaps", "driver",
    "drivers", "manager", "managers", "ceo", "staff", "team", "workshop", "workshops",
    "brief", "briefing", "pitch", "slide", "slides", "checklist", "check-list",
    "coaching", "mentoring", "storytelling", "lobby", "lobbying", "impeachment",
    "policy", "policies", "think", "tank", "paper", "papers", "abstract", "preprint",
    "preprints", "peer", "review", "gentrification", "sprawl", "housing", "slum", "slums",
    "smart", "city", "cities", "hub", "hubs", "mall", "malls", "resort", "resorts",
    "masterplan", "retrofit", "retrofitting", "greenfield", "brownfield", "zoning",
    "walkability", "placemaking", "livability", "cohousing", "coliving",
    # Medicina / biología / psicología / ciencias sociales
    "screening", "follow-up", "followup", "stent", "stents", "bypass", "by-pass",
    "shunt", "graft", "flap", "bolus", "kit", "kits", "test", "tests", "gold", "standard",
    "clearance", "washout", "cross-over", "crossover", "blotting", "western", "blot",
    "primer", "primers", "knockout", "barcode", "barcoding", "biofilm", "biofilms",
    "burnout", "bullying", "cyberbullying", "mobbing", "coping", "mindfulness",
    "empowerment", "mainstreaming", "backlash", "framing", "agenda-setting",
    "gatekeeping", "accountability", "responsiveness", "agency", "habitus",
    "performance", "performances", "queer", "gender", "embodiment", "self",
    "skills", "skill", "life-skills", "literacy", "dropout", "homeschooling",
})

# Palabras ambiguas en español/inglés que NO debemos contar sueltas como anglicismos
_EXCLUIR_ANGLICISMO_SIMPLE = frozenset({
    "panel", "big", "deep", "random", "forest", "machine", "open", "source", "smart",
    "city", "cities", "gold", "standard", "think", "tank", "fake", "news", "peer",
    "review", "self", "gender", "agency", "sample", "bias", "target", "driver",
    "learning", "mesh", "grid", "node", "gap", "hub", "post", "chat", "test", "kit",
    "laser", "radar", "led", "web", "app", "url", "api", "sql", "csv", "pdf", "xml",
    "html", "css", "gps", "gis", "bim", "cad", "fem", "cfd", "iot", "ceo", "odd",
    "odds", "brief", "pitch", "slide", "staff", "team", "blog", "wiki", "mall",
    "resort", "boom", "crash", "stock", "shock", "score", "proxy", "dummy", "input",
    "output", "cluster", "online", "software", "hardware", "paper", "abstract",
})
# Nota: arriba separaremos los unigramas inequívocamente técnicos ingleses vs bigramas técnicos!

_ANGLICISMOS_UNIGRAMA = frozenset({
    # Computación / datos / estadística / ingeniería
    "software", "softwares", "hardware", "online", "offline", "dataset", "datasets", "database",
    "framework", "frameworks", "benchmark", "benchmarking", "bootstrap", "bootstrapping",
    "cluster", "clusters", "clustering", "input", "inputs", "output", "outputs",
    "outlier", "outliers", "dummy", "dummies", "logit", "probit", "tobit", "anova",
    "manova", "ancova", "kernel", "spline", "splines", "boxplot", "scatterplot",
    "cutoff", "baseline", "endpoint", "endpoints", "outcome", "outcomes",
    "score", "scores", "scoring", "ranking", "rankings", "rating", "ratings",
    "sampling", "proxy", "proxies", "pipeline", "pipelines", "workflow", "workflows",
    "overfitting", "underfitting", "backpropagation", "embedding", "embeddings",
    "blockchain", "website", "websites", "email", "emails", "script", "scripts",
    "server", "servers", "router", "wifi", "bluetooth", "lidar", "pixel", "pixels",
    "buffer", "offset", "layout", "spss", "stata", "matlab", "python", "arcgis", "qgis",
    "autocad", "opensource", "plugin", "plugins", "streaming", "podcast", "podcasts",
    "crowdfunding", "crowdsourcing", "hashtag", "hashtags", "tweet", "tweets",
    "paywall", "influencer", "influencers", "web", "peak", "cloud",
    # Economía / gestión / política pública / urbanismo
    "shock", "shocks", "spillover", "spillovers", "tradeoff", "tradeoffs",
    "startup", "startups", "stakeholder", "stakeholders", "governance",
    "branding", "marketing", "stock", "stocks", "holding", "holdings",
    "default", "spread", "spreads", "leasing", "factoring", "franchising", "outsourcing",
    "downsizing", "networking", "coworking", "retail", "commodity", "commodities",
    "boom", "crash", "dumping", "trademark", "copyright", "performance", "feedback",
    "insight", "insights", "mindset", "engagement", "turnover", "compliance", "roadmap",
    "budget", "manager", "managers", "workshop", "workshops", "briefing", "checklist",
    "coaching", "mentoring", "storytelling", "lobby", "lobbying", "impeachment",
    "policy", "policies", "paper", "papers", "abstract", "preprint", "preprints",
    "gentrification", "sprawl", "housing", "slum", "slums", "masterplan", "retrofit",
    "retrofitting", "greenfield", "brownfield", "zoning", "walkability", "placemaking",
    "livability", "cohousing", "coliving", "mall", "malls", "resort", "resorts",
    "blog", "blogs", "hub", "hubs", "staff", "team", "gap", "gaps", "target", "targets",
    "driver", "drivers", "bias", "sample", "lockdown",
    # Medicina / biología / psicología / ciencias sociales
    "screening", "followup", "stent", "stents", "bypass", "shunt", "graft", "flap",
    "bolus", "kit", "kits", "test", "tests", "clearance", "washout", "crossover",
    "primers", "knockout", "barcoding", "biofilm", "biofilms", "burnout", "bullying",
    "cyberbullying", "mobbing", "coping", "mindfulness", "empowerment", "mainstreaming",
    "backlash", "framing", "gatekeeping", "accountability", "responsiveness", "queer",
    "embodiment", "skills", "skill", "literacy", "dropout", "homeschooling",
    "kanban", "scrum", "agile", "kaizen",
})

_RE_ANGLICISMO_MULTI = re.compile(
    r"\b(?:machine\s+learning|deep\s+learning|random\s+forest|big\s+data|open\s+data|"
    r"data\s+mining|text\s+mining|cloud\s+computing|open\s+source|open\s+access|"
    r"peer\s+review|think\s+tanks?|fake\s+news|fact-?checking|gold\s+standard|"
    r"odds\s+ratio|p-?values?|box-?plots?|cut-?off|follow-?up|trade-?offs?|"
    r"start-?ups?|spin-?offs?|know-?how|check-?list|e-?learning|e-?commerce|"
    r"e-?government|e-?health|e-?mails?|wi-?fi|by-?pass|plug-?ins?|smart\s+cit(?:y|ies)|"
    r"smart\s+grids?|agenda-?setting|western\s+blot|cross-?over|joint\s+ventures?|"
    r"due\s+diligence|free\s+cash\s+flow|top-?down|bottom-?up|supply\s+chain|"
    r"value\s+chain|lean\s+manufacturing|six\s+sigma|just\s+in\s+time|design\s+thinking|"
    r"venture\s+capital|private\s+equity|hedge\s+funds?|crowding\s+(?:out|in)|"
    r"moral\s+hazard|free\s+riders?|rent\s+seeking|path\s+dependence|policy\s+making|"
    r"welfare\s+state|soft\s+power|hard\s+power|soft\s+law|hard\s+law|common\s+law|"
    r"civil\s+law|judicial\s+review|due\s+process|focus\s+groups?|case\s+stud(?:y|ies)|"
    r"grounded\s+theory|t-?test|chi-?square|real\s+time)\b",
    re.I,
)


def contar_citas_autor_ano(texto: str) -> int:
    total = 0
    for m in _RE_CITA_PAREN_BLOQUE.finditer(texto):
        interior = m.group(1)
        if not re.search(r"\b(?:19|20)\d{2}\b", interior):
            continue
        # Contar cada cita autor-año separada por ';' (o única)
        partes = interior.split(";")
        for p in partes:
            if _RE_CITA_PAREN_ITEM.search(p):
                total += 1
    total += len(_RE_CITA_NARRATIVA.findall(texto))
    return total


def contar_anglicismos_tecnicos(texto: str) -> tuple[int, list[str]]:
    """Cuenta y extrae términos técnicos en inglés en prosa española (excluye mayúsculas iniciales de nombres propios)."""
    hits: list[str] = []
    # 1) Expresiones multipalabra / con guion
    for m in _RE_ANGLICISMO_MULTI.finditer(texto):
        hits.append(re.sub(r"\s+", " ", m.group(0).lower()))
    texto_sin_multi = _RE_ANGLICISMO_MULTI.sub(" ", texto)
    # 2) Unigramas técnicos en minúscula (o inicio de oración no parte de entidad inglesa)
    palabras = re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñü]+", texto_sin_multi)
    for i, w in enumerate(palabras):
        wl = w.lower()
        if wl not in _ANGLICISMOS_UNIGRAMA:
            continue
        # Si está capitalizada y rodeada de palabras capitalizadas (título/institución en inglés), omitir
        if w[0].isupper():
            vec = palabras[max(0, i - 2): i] + palabras[i + 1: i + 3]
            if any(v[0].isupper() for v in vec):
                continue
        hits.append(wl)
    return len(hits), hits


def cargar_revisor():
    spec = importlib.util.spec_from_file_location("revisar_papers", RUTA_REVISOR)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rasgos_vitalidad(texto: str, rv) -> dict[str, float]:
    pleg = rv.plegar(texto)
    toks = rv.tokenizar(texto)
    n = max(len(toks), 1)
    por100 = 100.0 / max(n, 30)
    cop = len(_RE_COPULA.findall(pleg))
    acc = len(_RE_VERBO_ACCION.findall(pleg))
    anclas = len(_RE_ANCLA_CONCRETA.findall(pleg))
    parrafos = rv.dividir_parrafos(texto)
    oraciones = rv.dividir_oraciones(texto)
    p1 = len(rv.tokenizar(parrafos[0])) if parrafos else 0
    pu = len(rv.tokenizar(parrafos[-1])) if parrafos else 0
    o1 = len(rv.tokenizar(oraciones[0])) if oraciones else 0
    ou = len(rv.tokenizar(oraciones[-1])) if oraciones else 0
    par_1_oracion = (
        sum(1 for p in parrafos if len(rv.dividir_oraciones(p)) == 1 and len(rv.tokenizar(p)) <= 12)
        / max(len(parrafos), 1)
    )
    n_citas = contar_citas_autor_ano(texto)
    n_citas_num = len(_RE_CITA_NUMERICA.findall(texto))
    n_ang, _ = contar_anglicismos_tecnicos(texto)
    return {
        "copula_100": cop * por100,
        "accion_100": acc * por100,
        "ratio_accion_copula": acc / max(cop, 1),
        "anclas_100": anclas * por100,
        "palabras_p1": float(p1),
        "palabras_p_final": float(pu),
        "palabras_o1": float(o1),
        "palabras_o_final": float(ou),
        "frac_parrafo_eslogan": par_1_oracion,
        "palabras": float(n),
        "citas_autor_ano_100": n_citas * por100,
        "citas_numericas_100": n_citas_num * por100,
        "anglicismos_tecnicos_100": n_ang * por100,
    }


def resumir_grupo(filas: list[dict[str, float]]) -> dict[str, dict[str, float]]:
    if not filas:
        return {}
    claves = list(filas[0].keys())
    salida = {}
    for k in claves:
        vals = np.array([f[k] for f in filas], dtype=float)
        salida[k] = {
            "media": round(float(vals.mean()), 4),
            "mediana": round(float(np.median(vals)), 4),
            "desv": round(float(vals.std()), 4),
            "p10": round(float(np.percentile(vals, 10)), 3),
            "p25": round(float(np.percentile(vals, 25)), 3),
            "p75": round(float(np.percentile(vals, 75)), 3),
            "p90": round(float(np.percentile(vals, 90)), 3),
        }
    return salida


def extraer_ventana_600p(cuerpo: str) -> str:
    """Extrae una ventana contigua de ~550–800 palabras del tercio central del cuerpo.

    Permite comparar en igualdad de largo contra ``docs/radiografia-corpus-cl.json``
    (mediana 440–730 palabras) y calibrar ``PERFILES_GENERO["paper"]`` para ``revisar.py``
    sin sesgo de largo en métricas tipo TTR como ``diversidad_inicios``.
    """
    pars = [p for p in cuerpo.split("\n\n") if len(p.split()) >= 20]
    if len(pars) < 4:
        return ""
    mid = len(pars) // 3
    win, wc = [], 0
    for p in pars[mid:]:
        win.append(p)
        wc += len(p.split())
        if wc >= 550:
            break
    txt = "\n\n".join(win)
    n = len(txt.split())
    return txt if 350 <= n <= 1200 else ""


_VERBOS_ACADEMICOS = (
    "señala", "señalan", "plantea", "plantean", "sostiene", "sostienen",
    "propone", "proponen", "muestra", "muestran", "evidencia", "evidencian",
    "sugiere", "sugieren", "demuestra", "demuestran", "indica", "indican",
    "afirma", "afirman", "argumenta", "argumentan", "destaca", "destacan",
    "concluye", "concluyen", "encuentra", "encuentran", "observa", "observan",
    "estima", "estiman", "analiza", "analizan", "examina", "examinan",
    "identifica", "identifican", "reporta", "reportan", "revela", "revelan",
    "dijo", "explico", "explica", "explican",
)
_CONECTORES_ACADEMICOS = (
    "sin embargo", "ademas", "por lo tanto", "no obstante", "por otro lado",
    "por otra parte", "asimismo", "en consecuencia", "en este sentido",
    "es decir", "por su parte", "de este modo", "en primer lugar",
    "en segundo lugar", "finalmente", "en resumen", "en conclusion",
    "cabe señalar", "cabe destacar", "a partir de", "en relacion con",
    "con respecto a", "en cambio", "ahora bien",
)


def construir_radiografia(registros: list[dict]) -> dict:
    rv = cargar_revisor()
    filas_cuerpo: list[dict[str, float]] = []
    filas_ventana: list[dict[str, float]] = []
    filas_abstract: list[dict[str, float]] = []
    por_revista: dict[str, list[dict[str, float]]] = defaultdict(list)
    por_disciplina: dict[str, list[dict[str, float]]] = defaultdict(list)
    meta_revistas: dict[str, dict] = {}

    # Conteo empírico de términos técnicos en inglés + colisiones con _INGLES de revisar.py
    ang_docs: Counter[str] = Counter()
    ang_occ: Counter[str] = Counter()
    ang_disc: dict[str, Counter[str]] = defaultdict(Counter)
    ingles_revisar_docs: Counter[str] = Counter()
    ingles_revisar_occ: Counter[str] = Counter()
    lista_bloqueo_v5 = set(getattr(rv, "_INGLES", set()))

    # Verbos académicos, conectores y auditoría con revisar.py actual (sobre ventanas ~600p)
    conteo_verbos: Counter[str] = Counter()
    conteo_conectores: Counter[str] = Counter()
    audit_notas: list[int] = []
    audit_aprobados = 0
    audit_problemas: Counter[str] = Counter()
    audit_bloqueantes: Counter[str] = Counter()
    citas_apa_revistas: list[float] = []

    fechas = []
    palabras_totales = 0

    for rec in registros:
        cuerpo = rec.get("cuerpo", "")
        if len(cuerpo.split()) < 600:
            continue
        rasgos = rv.extraer_rasgos(cuerpo)
        rasgos.update(rasgos_vitalidad(cuerpo, rv))
        filas_cuerpo.append(rasgos)
        por_revista[rec["revista_clave"]].append(rasgos)
        por_disciplina[rec["disciplina"]].append(rasgos)
        meta_revistas[rec["revista_clave"]] = {
            "nombre": rec["revista"],
            "institucion": rec["institucion"],
            "disciplina": rec["disciplina"],
            "indexacion": rec["indexacion"],
        }
        fechas.append(rec["fecha"])
        palabras_totales += int(rasgos["palabras"])
        if rec["revista_clave"] not in ("rev_medica_chile", "rehj_pucv", "rev_derecho_pucv"):
            citas_apa_revistas.append(rasgos["citas_autor_ano_100"])

        # Verbos y conectores académicos (plegado)
        pleg = rv.plegar(cuerpo)
        toks_pleg = re.findall(r"[a-zñ]+", pleg)
        c_tok = Counter(toks_pleg)
        for v in _VERBOS_ACADEMICOS:
            vp = rv.plegar(v)
            if c_tok[vp]:
                conteo_verbos[v] += c_tok[vp]
        for con in _CONECTORES_ACADEMICOS:
            cp = rv.plegar(con)
            n_hit = len(re.findall(rf"\b{re.escape(cp)}\b", pleg))
            if n_hit:
                conteo_conectores[con] += n_hit

        # Ventana ~600 palabras (largo equivalente a prensa y prompts de evaluación)
        win_txt = extraer_ventana_600p(cuerpo)
        if win_txt:
            r_win = rv.extraer_rasgos(win_txt)
            r_win.update(rasgos_vitalidad(win_txt, rv))
            filas_ventana.append(r_win)
            # Evaluar cómo califica hoy revisar.py --genero paper a papers humanos reales
            res_rev = rv.revisar(win_txt, genero="paper")
            audit_notas.append(res_rev["nota"])
            if res_rev["veredicto"] == "APROBADO":
                audit_aprobados += 1
            for b in res_rev.get("bloqueantes", []):
                audit_bloqueantes[b["tipo"]] += 1
            for p in res_rev.get("problemas", []):
                audit_problemas[p["tipo"]] += 1

        # Anglicismos técnicos empíricos
        _, hits = contar_anglicismos_tecnicos(cuerpo)
        if hits:
            ang_occ.update(hits)
            for h in set(hits):
                ang_docs[h] += 1
                ang_disc[h][rec["disciplina"]] += 1

        # Colisiones con _INGLES de revisar.py (usando exactamente su misma lógica)
        sin_citas = rv.enmascarar_citas(unicodedata.normalize("NFC", cuerpo))
        palabras_orig = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", sin_citas)
        hits_v5 = []
        for i, w in enumerate(palabras_orig):
            if w.lower() not in lista_bloqueo_v5 or w[0].isupper():
                continue
            vec = palabras_orig[max(0, i - 2): i] + palabras_orig[i + 1: i + 3]
            if any(v[0].isupper() for v in vec):
                continue
            hits_v5.append(w.lower())
        if hits_v5:
            ingles_revisar_occ.update(hits_v5)
            ingles_revisar_docs.update(set(hits_v5))

        # Abstract
        abst = rec.get("abstract", "")
        if abst and len(abst.split()) >= 60 and es_espanol(abst, min_palabras=40):
            r_abs = rv.extraer_rasgos(abst)
            r_abs.update(rasgos_vitalidad(abst, rv))
            filas_abstract.append(r_abs)

    res_cuerpo = resumir_grupo(filas_cuerpo)
    res_ventana = resumir_grupo(filas_ventana)
    res_abstract = resumir_grupo(filas_abstract)

    # Bloque PERFILES_GENERO["paper"] exacto (mismas 11 claves de revisar.py)
    claves_perfil_base = [
        "cv_oracion", "media_oracion", "oraciones_parrafo", "comas_oracion",
        "dos_puntos_100", "comillas_100", "cifras_100", "propios_100",
        "nominal_100", "inicio_articulo", "diversidad_inicios",
    ]
    claves_perfil_ext = claves_perfil_base + [
        "mattr", "ratio_accion_copula", "anclas_100", "parentesis_100",
        "punto_coma_100", "gerundio_100", "mente_100",
        "citas_autor_ano_100", "anglicismos_tecnicos_100",
    ]

    def _banda_de(dic: dict, k: str) -> list[float]:
        d = dic[k]
        dec = 3 if k in ("cv_oracion",) else (1 if k in ("media_oracion",) else 2)
        return [round(d["p10"], dec), round(d["p90"], dec)]

    # Para PERFILES_GENERO["paper"] en revisar.py usamos las bandas p10-p90 de ventanas
    # de ~600 palabras (largo real evaluado por revisar.py, sin sesgo TTR en diversidad_inicios).
    perfil_paper = {k: _banda_de(res_ventana, k) for k in claves_perfil_base}
    perfil_paper_ext = {k: _banda_de(res_ventana, k) for k in claves_perfil_ext}
    perfil_paper_completo = {k: _banda_de(res_cuerpo, k) for k in claves_perfil_ext}
    perfil_abstract = {k: _banda_de(res_abstract, k) for k in claves_perfil_base if k in res_abstract}

    n_docs = len(filas_cuerpo)
    terminos_ingles = []
    for term, n_d in ang_docs.most_common(120):
        if n_d < 2:
            continue
        terminos_ingles.append({
            "termino": term,
            "articulos": n_d,
            "pct_articulos": round(100.0 * n_d / max(n_docs, 1), 2),
            "ocurrencias": ang_occ[term],
            "disciplinas_top": [d for d, _ in ang_disc[term].most_common(3)],
            "colisiona_ingles_v5": term in lista_bloqueo_v5,
        })

    colisiones_v5 = [
        {
            "termino": term,
            "articulos": n_d,
            "pct_articulos": round(100.0 * n_d / max(n_docs, 1), 2),
            "ocurrencias": ingles_revisar_occ[term],
        }
        for term, n_d in ingles_revisar_docs.most_common(40)
    ]

    por10k = 10000.0 / max(palabras_totales, 1)
    verbos_10k = [
        {"verbo": v, "ocurrencias": c, "por_10k": round(c * por10k, 2)}
        for v, c in conteo_verbos.most_common(30)
    ]
    conectores_10k = [
        {"conector": k, "ocurrencias": c, "por_10k": round(c * por10k, 2)}
        for k, c in conteo_conectores.most_common(25)
    ]

    # Comparación directa con prensa chilena pre-2022 si existe el archivo
    comparacion_prensa = {}
    if RUTA_RADIOGRAFIA_PRENSA.exists():
        prensa = json.loads(RUTA_RADIOGRAFIA_PRENSA.read_text(encoding="utf-8"))
        for k in claves_perfil_ext:
            if k not in res_cuerpo:
                continue
            fila_comp = {
                "paper_cuerpo_media": res_cuerpo[k]["media"],
                "paper_cuerpo_p50": res_cuerpo[k]["mediana"],
                "paper_ventana600_p10_p90": [res_ventana[k]["p10"], res_ventana[k]["p90"]],
                "paper_cuerpo_p10_p90": [res_cuerpo[k]["p10"], res_cuerpo[k]["p90"]],
            }
            if k in res_abstract:
                fila_comp["paper_abstract_media"] = res_abstract[k]["media"]
            for g in ("noticia", "columna", "editorial", "ensayo", "reportaje"):
                g_rasgos = prensa.get("por_genero", {}).get(g, {}).get("rasgos", {})
                if k in g_rasgos:
                    fila_comp[f"{g}_media"] = g_rasgos[k]["media"]
            comparacion_prensa[k] = fila_comp

    citas_apa_arr = np.array(citas_apa_revistas, dtype=float) if citas_apa_revistas else np.array([0.0])

    reporte = {
        "meta": {
            "version": "radiografia-papers-cl/1.1",
            "corte_temporal": "estrictamente <= 2022-10-31 (pre-ChatGPT)",
            "rango_fechas_observado": [min(fechas), max(fechas)] if fechas else [],
            "n_articulos": n_docs,
            "n_ventanas_600p": len(filas_ventana),
            "n_abstracts_es": len(filas_abstract),
            "n_revistas": len(por_revista),
            "n_disciplinas": len(por_disciplina),
            "palabras_totales_cuerpo": palabras_totales,
            "nota_perfil": (
                "perfil_genero_paper usa bandas p10-p90 medidas sobre ventanas contiguas de ~600 palabras "
                "(largo equiparable a prensa chilena y a las secciones evaluadas por revisar.py), evitando "
                "el sesgo de largo en diversidad_inicios sobre textos de 5.000+ palabras. "
                "perfil_genero_paper_completo ofrece las bandas sobre artículo íntegro."
            ),
            "fuentes_acceso_abierto": "Portales OJS de universidades y sociedades científicas chilenas (SciELO Chile / WoS / Scopus / DOAJ)",
        },
        "perfil_genero_paper": perfil_paper,
        "perfil_genero_paper_extendido": perfil_paper_ext,
        "perfil_genero_paper_completo": perfil_paper_completo,
        "perfil_abstract_paper": perfil_abstract,
        "cuerpo": {
            "n": n_docs,
            "rasgos": res_cuerpo,
        },
        "cuerpo_ventana_600p": {
            "n": len(filas_ventana),
            "rasgos": res_ventana,
        },
        "abstract": {
            "n": len(filas_abstract),
            "rasgos": res_abstract,
        },
        "citas_estilo_apa_harvard": {
            "n": len(citas_apa_revistas),
            "nota": "Excluye Medicina (Vancouver numérico) y Derecho (notas al pie).",
            "media": round(float(citas_apa_arr.mean()), 4),
            "mediana": round(float(np.median(citas_apa_arr)), 4),
            "p10": round(float(np.percentile(citas_apa_arr, 10)), 3),
            "p90": round(float(np.percentile(citas_apa_arr, 90)), 3),
        },
        "auditoria_revisor_actual_sobre_humanos": {
            "version_revisor": getattr(rv, "VERSION", "?"),
            "n_ventanas_evaluadas": len(audit_notas),
            "tasa_aprobado_pct": round(100.0 * audit_aprobados / max(len(audit_notas), 1), 2),
            "nota_media": round(float(np.mean(audit_notas)), 2) if audit_notas else 0.0,
            "nota_mediana": round(float(np.median(audit_notas)), 2) if audit_notas else 0.0,
            "top_bloqueantes": dict(audit_bloqueantes.most_common(10)),
            "top_problemas": dict(audit_problemas.most_common(15)),
        },
        "por_revista": {
            k: {
                "n": len(v),
                **meta_revistas[k],
                "rasgos": resumir_grupo(v),
            }
            for k, v in sorted(por_revista.items(), key=lambda kv: -len(kv[1]))
        },
        "por_disciplina": {
            k: {
                "n": len(v),
                "rasgos": resumir_grupo(v),
            }
            for k, v in sorted(por_disciplina.items(), key=lambda kv: -len(kv[1]))
        },
        "verbos_academicos_10k": verbos_10k,
        "conectores_academicos_10k": conectores_10k,
        "terminos_ingles_tecnicos": terminos_ingles,
        "colisiones_lista_ingles_revisar_v5": colisiones_v5,
        "comparacion_vs_prensa": comparacion_prensa,
    }
    return reporte


def cargar_desde_cache() -> list[dict]:
    registros = []
    if not DIR_DATOS.exists():
        return registros
    for p in sorted(DIR_DATOS.glob("*/*.json")):
        try:
            registros.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            pass
    return registros


def imprimir_resumen(reporte: dict) -> None:
    m = reporte["meta"]
    print(
        f"\n=== RADIOGRAFÍA PAPERS CHILENOS PRE-2023 ===\n"
        f"Artículos: {m['n_articulos']} ({m['palabras_totales_cuerpo']:,} palabras) · "
        f"Abstracts ES: {m['n_abstracts_es']} · Revistas: {m['n_revistas']} · "
        f"Disciplinas: {m['n_disciplinas']} · Fechas: {m['rango_fechas_observado']}"
    )
    print("\n--- POR REVISTA ---")
    for k, info in reporte["por_revista"].items():
        r = info["rasgos"]
        print(
            f"  {k:20s} n={info['n']:3d} ({info['disciplina']:18s}) "
            f"pal={r['palabras']['mediana']:6.0f} cv={r['cv_oracion']['media']:.3f} "
            f"len={r['media_oracion']['media']:5.1f} nom={r['nominal_100']['media']:.2f} "
            f"par={r['parentesis_100']['media']:.2f} cit={r['citas_autor_ano_100']['media']:.2f} "
            f"ang={r['anglicismos_tecnicos_100']['media']:.2f}"
        )
    print("\n--- PERFIL_GENERO_PAPER (p10-p90) ---")
    print(json.dumps(reporte["perfil_genero_paper"], ensure_ascii=False, indent=2))
    print("\n--- TOP 20 TÉRMINOS INGLÉS TÉCNICOS ---")
    for t in reporte["terminos_ingles_tecnicos"][:20]:
        flag = " [COLISIONA _INGLES v5]" if t["colisiona_ingles_v5"] else ""
        print(f"  {t['termino']:20s} arts={t['articulos']:3d} ({t['pct_articulos']:5.1f}%) occ={t['ocurrencias']:4d}{flag}")


def main():
    ap = argparse.ArgumentParser(description="Recolecta y analiza papers académicos chilenos pre-2023.")
    ap.add_argument("--meta-por-revista", type=int, default=36, help="Artículos objetivo por revista (default: 36)")
    ap.add_argument("--workers", type=int, default=8, help="Revistas en paralelo (default: 8)")
    ap.add_argument("--solo-analizar", action="store_true", help="No descarga; reanaliza datos/papers_cl/")
    ap.add_argument("--salida", type=Path, default=RUTA_SALIDA_JSON)
    args = ap.parse_args()

    DIR_DATOS.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()

    if args.solo_analizar:
        registros = cargar_desde_cache()
        print(f"Cargados {len(registros)} artículos desde {DIR_DATOS}")
    else:
        registros = []
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(recolectar_revista, rev, args.meta_por_revista): rev["clave"] for rev in REVISTAS}
            for fut in as_completed(futs):
                clave = futs[fut]
                try:
                    recs = fut.result()
                    registros.extend(recs)
                except Exception as e:
                    print(f"  [ERROR {clave}] {type(e).__name__}: {e}")
        # Recargar consolidado para orden determinista
        registros = cargar_desde_cache()

    if not registros:
        raise SystemExit("No se recolectó ningún artículo.")

    reporte = construir_radiografia(registros)
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(json.dumps(reporte, ensure_ascii=False, indent=1), encoding="utf-8")
    imprimir_resumen(reporte)
    print(f"\nGuardado en {args.salida} ({time.monotonic() - t0:.1f}s)")


if __name__ == "__main__":
    main()
