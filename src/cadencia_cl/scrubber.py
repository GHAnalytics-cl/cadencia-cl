"""Limpieza reproducible de artículos y partición después de la deduplicación."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime
import hashlib
import json
import math
from pathlib import Path
import re
import tempfile
import unicodedata as ud

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

try:
    from datasketch import MinHash, MinHashLSH
except ImportError:
    MinHash = MinHashLSH = None


def _invisible(c):
    n = ord(c)
    return (ud.category(c) in {"Cf", "Cc", "Cs", "Co", "Cn"} or
            n in {0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x2800, 0x3164, 0xFFA0} or
            0x180B <= n <= 0x180F or 0xFE00 <= n <= 0xFE0F or
            0xE0100 <= n <= 0xE01EF)


def normalizar_unicode(texto):
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    salida = []
    for c in texto:
        if c in "\n\u2028\u2029":
            salida.append("\n")
        elif c.isspace():
            salida.append(" ")
        elif not _invisible(c):
            salida.append(c)
    return ud.normalize("NFC", "".join(salida))


def assert_cero_unicode_invisible(texto):
    for c in texto:
        if c != "\n" and (_invisible(c) or (c.isspace() and c != " ")):
            raise AssertionError(f"Carácter invisible U+{ord(c):04X}")


def _plano(texto):
    return " ".join(normalizar_unicode(texto).split())


def _clave(texto):
    return "".join(c for c in ud.normalize("NFD", texto.casefold()) if not ud.combining(c))


AGENCIA = re.compile(r"\b(?:efe|afp|reuters|associated press|ap|europa press|bbc mundo|dw|sputnik|rt)\b", re.I)
CREDITO = re.compile(r"^(?:por\s+|fuente\s*:\s*|con (?:informacion|datos) de\s+|agencias?\s*[:/-]?\s*)?"
                     r"(?:agencia\s+)?(?:efe|afp|reuters|associated press|ap|europa press|bbc mundo|dw|sputnik|rt)"
                     r"(?:\s*[/|–-].*)?[.!]?$", re.I)
RUIDO_HTML = re.compile(r"(?:caption|wp-caption|twitter-tweet|instagram-media|fb-post|facebook-post|"
                        r"tiktok-embed|newsletter|related|relacionad|read-more|lea-tambien|te-puede-interesar|"
                        r"pie-de-foto|photo-credit|embed-social|publicidad|social-share|byline|timestamp)", re.I)
RUIDO = re.compile(r"^(?:(?:lea|lee|leer|vea|mira) tambien\b|te (?:puede|podria) interesar\b|"
                   r"(?:foto(?:grafia)?s?|imagen|credito|pie de foto|publicidad)\s*[:|]|"
                   r"suscrib(?:ete|ase)\b|recibe (?:nuestro|el) (?:newsletter|boletin)\b|newsletter\b|"
                   r"compartir(?: en redes sociales| en)?[: ]*$|revive ac[aá] la transmision\b|"
                   r"descargar articulo en formato pdf\b)")
SHORTCODE_WP = re.compile(r"\[/?(?:vc_\w+|caption|embed|gallery|audio|video|su_\w+|et_pb_\w+)[^\]]*\]", re.I)
DATELINE = re.compile(r"^[A-ZÁÉÍÓÚÜÑ][\wÁÉÍÓÚÜÑáéíóúüñ .-]{1,38},\s*"
                      r"\d{1,2}\s+(?:de\s+)?[a-záéíóú]{3,10}\.?"
                      r"(?:\s+(?:de\s+)?\d{4})?\s*(?:[.:\-–—]+\s*)", re.I)
LUGAR = re.compile(r"^(?:Santiago(?: de Chile)?|Valparaíso|Concepción|Antofagasta|Temuco|"
                   r"La Serena|Puerto Montt|Punta Arenas|Valdivia)(?:,\s*Chile)?\s*(?:\.?[-–—]|\.—)\s*", re.I)
HORA = re.compile(r"^(?:(?:publicado|actualizado)(?: el)?\s*[:|]?\s*)?"
                  r"(?:(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo),?\s+)?"
                  r"(?:(?:\d{1,4}[-/.]\d{1,2}[-/.]\d{2,4}|\d{1,2} de \w+ de \d{4})"
                  r"(?:\s*(?:[,|–-]|a las)?\s*\d{1,2}:\d{2})?|\d{1,2}:\d{2})(?:\s*(?:hrs?\.?|horas))?$")
BLOQUES = {"p", "div", "section", "article", "blockquote", "li", "br", "h2", "h3", "h4", "table", "tr"}


def _html(soup):
    for tag in soup.select("script, style, iframe, figure, figcaption, picture, img, video, audio, "
                           "embed, object, aside, nav, footer, header, form, button, time, noscript, "
                           "svg, template, h1, head, [hidden]"):
        tag.decompose()
    for tag in list(soup.find_all(True)):
        if tag.attrs and RUIDO_HTML.search(" ".join([tag.get("id", ""), *tag.get("class", [])])):
            tag.decompose()

    # WordPress publica a veces el rótulo y los enlaces de relacionados en nodos hermanos.
    for el in soup.find_all(["p", "h2", "h3", "h4"]):
        if el.parent is None:
            continue
        if not RUIDO.match(_clave(el.get_text(" ", strip=True))):
            continue
        sibling = el.find_next_sibling()
        while sibling and sibling.find("a") and sibling.get_text("", strip=True) == "".join(
                a.get_text("", strip=True) for a in sibling.find_all("a")):
            following = sibling.find_next_sibling()
            sibling.decompose()
            sibling = following
        el.decompose()

    root = soup.find("article") or soup.body or soup
    chunks = []

    def visit(node):
        if isinstance(node, Comment):
            return
        if isinstance(node, NavigableString):
            chunks.append(re.sub(r"\s+", " ", str(node)))
        elif isinstance(node, Tag):
            if node.name in BLOQUES:
                chunks.append("\n")
            for child in node.children:
                visit(child)
            if node.name in BLOQUES:
                chunks.append("\n")

    visit(root)
    return "".join(chunks)


def limpiar_texto(texto, autor="", *, html=False):
    if html:
        doc = texto if isinstance(texto, BeautifulSoup) else BeautifulSoup(texto, "lxml")
        texto = _html(doc)
    texto = SHORTCODE_WP.sub("", texto)
    lineas = [_plano(linea) for linea in normalizar_unicode(texto).split("\n")]
    parrafos = [p for p in lineas if p and not RUIDO.match(_clave(p)) and not HORA.fullmatch(_clave(p))]
    firma = _clave(_plano(autor))
    def es_firma(p):
        sin_prefijo = re.sub(r"^(?:por|escrito por)\s+", "", _clave(p)).strip(" .")
        if firma and sin_prefijo == firma:
            return True
        nombre = r"[A-ZÁÉÍÓÚÑ][a-záéíóúüñA-ZÁÉÍÓÚÑ'’-]+"
        if re.fullmatch(rf"(?:Por|Escrito por) {nombre}(?: (?:del? |la )?{nombre}){{1,4}}", p):
            return True
        return len(p.split()) < 35 and bool(re.search(r"\b(?:columna|articulo) publicad[ao] en\b", _clave(p)))
    while parrafos and es_firma(parrafos[0]):
        parrafos.pop(0)
    while parrafos and es_firma(parrafos[-1]):
        parrafos.pop()
    if parrafos:
        parrafos[0] = LUGAR.sub("", DATELINE.sub("", parrafos[0]))
    return "\n\n".join(filter(None, parrafos)).strip()


def fecha_periodo(valor):
    s = str(valor or "").strip()
    try:
        dia = date.fromisoformat(s)
    except ValueError:
        try:
            dia = datetime.fromisoformat(s).date()
        except ValueError:
            for fmt in ("%d/%m/%Y", "%d-%m-%Y"):
                try:
                    dia = datetime.strptime(s, fmt).date()
                    break
                except ValueError:
                    pass
            else:
                raise ValueError("fecha_invalida") from None
    if not date(2010, 1, 1) <= dia <= date(2024, 12, 31):
        raise ValueError("fecha_fuera_rango")
    return dia.isoformat(), "pre_2022_11" if dia < date(2022, 11, 1) else "2022_11_a_2024"


def _palabras(texto):
    return re.findall(r"[^\W_]+", texto.casefold())


def limpiar_articulo(raw, min_palabras=140, max_palabras=1200):
    if not isinstance(raw, dict):
        raise ValueError("registro_invalido")
    campos = {}
    for k in ("id", "fuente", "url", "titulo", "autor", "categoria"):
        campos[k] = _plano(str(raw.get(k) or ""))
    if not campos["id"] or not campos["fuente"]:
        raise ValueError("falta_identidad")
    fecha, periodo = fecha_periodo(raw.get("fecha"))
    if AGENCIA.search(campos["autor"]) or AGENCIA.search(campos["fuente"]):
        raise ValueError("agencia")
    html = raw.get("html")
    valor = html or raw.get("texto") or ""
    if not isinstance(valor, str):
        raise ValueError("texto_invalido")
    # Detectar créditos incluso en un byline que el limpiador descartará.
    if html:
        doc = BeautifulSoup(html, "lxml")
        if any(AGENCIA.search(e.get_text(" ", strip=True)) for e in doc.select(
                '[rel~="author"], [itemprop="author"], [class*="byline"]')):
            raise ValueError("agencia")
        valor = _html(doc)
    credito = [linea for line in normalizar_unicode(valor).splitlines() if (linea := _plano(line))]
    if any((CREDITO.fullmatch(_clave(p)) or
            (p.lower().startswith(("por ", "escrito por ")) and len(p.split()) <= 12 and AGENCIA.search(p)))
           for p in credito[:2] + credito[-2:]):
        raise ValueError("agencia")
    texto = limpiar_texto(valor, campos["autor"])
    ps = texto.split("\n\n")
    if (any(CREDITO.fullmatch(_clave(p)) for p in (ps[:2] + ps[-2:])) or
            re.match(r"^(?:efe|afp|reuters|associated press|ap|europa press|bbc mundo|dw|sputnik|rt)\s*[.:-]+\s", ps[0], re.I) or
            re.match(r"^.{0,65}\((?:EFE|AFP|Reuters|AP|Europa Press|Associated Press|BBC Mundo|DW|Sputnik|RT)\)\s*[.,:–—-]", ps[0], re.I)
            or re.search(r"(?:\b(?:fuente|con informacion de)\s*:?\s*|\()[ ]*(?:efe|afp|ap|reuters|associated press|europa press|bbc mundo|dw|sputnik|rt)\)?[.\s]*$", _clave(ps[-1]))):
        raise ValueError("agencia")
    categoria = _clave(campos["categoria"] + " " + campos["titulo"])
    if re.search(r"\b(?:horoscopo|farandula|resultados deportivos|tabla de posiciones|marcadores en vivo)\b", categoria):
        raise ValueError("categoria_excluida")
    if re.search(r"(?:https?://|www\.)", texto, re.I):
        raise ValueError("link_crudo")
    letras = [c for c in texto if c.isalpha()]
    if letras and sum(c.isupper() for c in letras) > 0.5 * len(letras):
        raise ValueError("mayusculas")
    if sum(bool(re.search(r"\b\d+\s*[-:]\s*\d+\b", p)) for p in ps) >= max(3, len(ps) * .6):
        raise ValueError("lista_resultados")
    counts = [len(_palabras(p)) for p in ps]
    if len(ps) == 1 and counts[0] > 350:
        raise ValueError("muro_texto")
    n = 0
    kept = []
    for p, size in zip(ps, counts):
        if n + size > max_palabras:
            break
        kept.append(p)
        n += size
    if n < min_palabras:
        raise ValueError("demasiado_largo" if sum(counts) > max_palabras else "demasiado_corto")
    texto = "\n\n".join(kept)
    assert_cero_unicode_invisible(texto)
    etiqueta = _clave(str(raw.get("genero") or campos["categoria"]))
    genero = next((g for g in ("editorial", "reportaje", "ensayo", "columna") if g in etiqueta), "noticia")
    if genero == "noticia" and "cronica" in etiqueta:
        genero = "reportaje"
    if genero == "noticia" and "opinion" in etiqueta:
        genero = "columna"
    sha = hashlib.sha256(" ".join(_palabras(texto)).encode()).hexdigest()
    return dict(campos, fecha=fecha, periodo=periodo, genero=genero, texto=texto,
                palabras=n, recortado=len(kept) < len(ps), sha256=sha)


def _shingles(texto):
    w = _palabras(texto)
    return {" ".join(w[i:i+5]) for i in range(len(w)-4)} or {" ".join(w)}


class Indice:
    """LSH acelera aciertos; el prefijo ordenado cubre falsos negativos de LSH.

    Un par Jaccard >= 4/5 comparte un shingle en los primeros n-ceil(4n/5)+1
    de cada conjunto ordenado con el mismo orden global.
    """
    def __init__(self, lsh=True):
        self.lsh = MinHashLSH(threshold=.8, num_perm=64) if lsh and MinHashLSH else None
        self.prefijos = defaultdict(list)
        self.sets = []

    def buscar_insertar(self, texto):
        s = _shingles(texto)
        prefijo = sorted(s)[:len(s) - (4 * len(s) + 4) // 5 + 1]
        def similar(i):
            t = self.sets[i]
            if min(len(s), len(t)) * 5 < max(len(s), len(t)) * 4:
                return False
            inter = len(s & t)
            return 5 * inter >= 4 * (len(s) + len(t) - inter)

        if self.lsh is not None:
            mh = MinHash(num_perm=64)
            mh.update_batch([v.encode() for v in sorted(s)])
            if any(similar(i) for i in self.lsh.query(mh)):
                return True
        candidatos = {i for v in prefijo for i in self.prefijos.get(v, ())}
        if any(similar(i) for i in candidatos):
            return True
        i = len(self.sets)
        self.sets.append(s)
        if self.lsh is not None:
            self.lsh.insert(i, mh)
        for v in prefijo:
            self.prefijos[v].append(i)
        return False


def particionar(filas, seed=42, valid=.05, test=.05):
    if not (valid >= 0 and test >= 0 and valid + test < 1):
        raise ValueError("Proporciones de partición inválidas")
    grupos = defaultdict(list)
    for f in filas:
        grupos[(f["fuente"], f["genero"])].append(f)
    def orden(f):
        return hashlib.sha256(f"{seed}:{f['sha256']}".encode()).digest()
    partes = {k: [] for k in ("train", "valid", "test")}
    # El redondeo acumulativo permite representar también estratos pequeños.
    n = len(filas)
    min_valid = int(valid > 0 and n >= 1 + int(valid > 0) + int(test > 0))
    min_test = int(test > 0 and n >= 1 + int(valid > 0) + int(test > 0))
    n_hold = max(min_valid + min_test, min(max(0, n-1), math.floor(n * (valid + test) + .5)))
    n_valid = min(n_hold-min_test, max(min_valid, math.floor(n_hold * valid / (valid + test) + .5))) if n_hold else 0
    total = 0
    reservados = 0
    for grupo in sorted(grupos):
        lote = sorted(grupos[grupo], key=orden)
        total += len(lote)
        hold = (2 * total * n_hold + n) // (2 * n) - reservados
        reservados += hold
        nv = ((2 * reservados * n_valid + n_hold) // (2 * n_hold) - len(partes["valid"])
              if n_hold else 0)
        partes["valid"].extend(lote[:nv])
        partes["test"].extend(lote[nv:hold])
        partes["train"].extend(lote[hold:])
    return partes


def verificar_particiones(partes):
    # Verifica incluso duplicados dentro de cada partición (y todas las parejas entre ellas).
    indice = Indice(lsh=False)
    vistos = set()
    for nombre, filas in partes.items():
        for f in filas:
            if f["sha256"] in vistos or indice.buscar_insertar(f["texto"]):
                raise ValueError(f"Solapamiento en {nombre}: {f['id']}")
            vistos.add(f["sha256"])


def procesar(entrada, salida, *, min_palabras=140, max_palabras=1200, seed=42, valid=.05, test=.05):
    if not (0 < min_palabras <= max_palabras):
        raise ValueError("Límites de palabras inválidos")
    entrada, salida = Path(entrada), Path(salida)
    archivos = sorted(entrada.glob("*.jsonl")) if entrada.is_dir() else [entrada]
    if not archivos:
        raise ValueError("No hay JSONL de entrada")
    salidas = {salida / f"{k}.jsonl" for k in ("limpio", "train", "valid", "test")}
    if {p.resolve() for p in archivos} & {p.resolve() for p in salidas}:
        raise ValueError("La entrada y la salida se solapan")
    candidatas, rechazos, total = [], Counter(), 0
    for path in archivos:
        with path.open(encoding="utf-8") as f:
            for linea in f:
                total += 1
                try:
                    candidatas.append(limpiar_articulo(json.loads(linea), min_palabras, max_palabras))
                except json.JSONDecodeError:
                    rechazos["json_invalido"] += 1
                except ValueError as e:
                    rechazos[str(e)] += 1
    indice, hashes, ids, urls, limpias = Indice(), set(), set(), set(), []
    for fila in sorted(candidatas, key=lambda f: (f["fecha"], f["fuente"], f["id"], f["sha256"], f["url"])):
        sha, ident, url = fila["sha256"], fila["id"], fila["url"]
        if sha in hashes:
            rechazos["duplicado_exacto"] += 1
        elif ident in ids or (url and url in urls):
            rechazos["duplicado_identidad"] += 1
        elif indice.buscar_insertar(fila["texto"]):
            rechazos["duplicado_cercano"] += 1
        else:
            limpias.append(fila)
            hashes.add(sha)
            ids.add(ident)
            urls.add(url)
    del indice
    partes = particionar(limpias, seed, valid, test)
    verificar_particiones(partes)
    resumen = dict(leidos=total, aceptados=len(limpias), recortados=sum(f["recortado"] for f in limpias),
                   rechazos=dict(sorted(rechazos.items())), particiones={k: len(v) for k, v in partes.items()},
                   periodos=dict(Counter(f["periodo"] for f in limpias)),
                   estratos={k: dict(Counter(f"{f['fuente']} | {f['genero']}" for f in fs))
                             for k, fs in partes.items()}, solapamientos=0)
    salida.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=salida) as tmp:
        staging = Path(tmp)
        for nombre, filas in {"limpio": limpias, **partes}.items():
            with (staging / f"{nombre}.jsonl").open("w", encoding="utf-8") as f:
                for fila in filas:
                    print(json.dumps(fila, ensure_ascii=False), file=f)
        (staging / "resumen_limpieza.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2) + "\n")
        for archivo in staging.iterdir():
            archivo.replace(salida / archivo.name)
    return resumen
