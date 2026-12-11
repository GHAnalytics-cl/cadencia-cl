#!/usr/bin/env python3
"""Cura SFT y DPO v2 con textos locales, sin inferencia. Ejecutar desde la raíz."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import random
import re
from tempfile import TemporaryDirectory
import unicodedata

from mlx_lm.tokenizer_utils import load as load_tokenizer
from mlx_lm.tuner.datasets import ChatDataset

from cadencia_cl.dpo_mlx import tokenizar_par
from cadencia_cl.prompts_sintesis import (
    construir_ejemplo_desde_brief, construir_ejemplo_reescritura, contar_palabras,
    parsear_brief, validar_ancla, verificar_preservacion,
)
from cadencia_cl.scrubber import normalizar_unicode
from cadencia_cl.sft_mlx import secuencia_respuesta, sin_razonamiento
from cadencia_cl.slopbench import analizar_texto, detectar_unicode_invisible, dividir_parrafos

ANCLA = "anclas_formato"
REESC = "reescritura"
BRIEF = "desde_brief"
# Omisiones editoriales, notas al pie, restos de HTML/Markdown y palabras decapitadas.
INICIO_ROTO = re.compile(
    r"""^[\s“«"'‘]*(?:[\[(]?\s*(?:…|\.{2,})|\[\s*\d+\s*\]|[\])},;:.*#<>]|&\w+;|[a-záéíóúñü])"""
)
RESTOS_WEB = re.compile(
    r"^\s*(?:leer a continuación|sigue leyendo|le[ae] también|lee aquí|ver todas las columnas|"
    r"por:\s|\d+\s*min(?:utos)?(?:\s+(?:de )?lectura)?\s*$|columna publicada|"
    r"(?:carta|columna) de .{0,180}publicad[oa] en|fuente:\s|ver video:|"
    r"ver presentación\s*$|descarga aquí|más detalles aquí|={6,}\s*$)", re.I | re.M,
)
NEGATIVA = re.compile(
    r"^(?:(?:lo siento|lamentablemente)[,.]?\s*)?(?:no (?:puedo|es posible) "
    r"(?:reescribir|redactar|generar|elaborar|cumplir|proporcionar)|como (?:modelo|asistente) de )", re.I,
)


def leer(path):
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def huella(texto):
    s = " ".join(unicodedata.normalize("NFKC", texto).casefold().split())
    return hashlib.sha256(s.encode()).hexdigest()


def claves(row):
    dpo = "chosen" in row
    msgs = row["messages"] if dpo else row["messages"][:-1]
    target = row["chosen"] if dpo else row["messages"][-1]["content"]
    # Ignorar diferencias en el system al comprobar el encargo del usuario.
    return {("id", row["meta"]["id"]), ("prompt", huella(msgs[-1]["content"])), ("target", huella(target))}


@lru_cache(maxsize=16384)
def calidad(texto):
    a = analizar_texto(texto)
    return a["slop_index"], a["componentes"]["registro"], a["unicode_invisible"]["total"], a["n_palabras"]


def prosa_limpia(texto):
    parrafos = dividir_parrafos(texto)
    if not parrafos or contar_palabras(texto) < 35 * len(parrafos) or INICIO_ROTO.match(texto):
        return False
    if RESTOS_WEB.search(texto) or r"\$" in texto:
        return False
    palabras_texto = texto.casefold().split()
    ventanas = [tuple(palabras_texto[i:i+12]) for i in range(len(palabras_texto)-11)]
    if len(ventanas) - len(set(ventanas)) >= max(12, .08 * len(ventanas)):
        return False
    slop, registro, invisibles, palabras = calidad(texto)
    return slop <= 12.5 and registro == 0 and invisibles == 0 and palabras >= 35 * len(parrafos)


def desde_cache(datos, existentes, seed):
    cache = {(r["id"], r["tarea"]): r["raw"] for r in leer(datos / "sft/cache_train.jsonl")}
    for art in leer(datos / "limpio/train.jsonl"):
        fid = art["id"]
        texto = normalizar_unicode(art["texto"]).strip()
        for tarea in (BRIEF, REESC):
            raw = cache.get((fid, tarea))
            if not raw or (fid, tarea) in existentes or not prosa_limpia(texto):
                continue
            raw = normalizar_unicode(raw).strip()
            rng = random.Random(f"{seed}/{fid}/{tarea}")
            meta = {k: art[k] for k in ("id", "fuente", "genero", "fecha", "periodo")}
            if tarea == BRIEF:
                try:
                    brief = parsear_brief(raw)
                except (ValueError, TypeError):
                    continue
                if len(brief["hechos_clave"]) < 2:
                    continue
                row = construir_ejemplo_desde_brief(texto, brief, rng=rng, meta=meta)
            else:
                if contar_palabras(raw) < max(70, int(.42 * contar_palabras(texto))):
                    continue
                v = verificar_preservacion(texto, raw, umbral=.70)
                if v["proporcion"] < .70 or len(v["cifras_nuevas"]) > 2:
                    continue
                meta["preservacion"] = v["proporcion"]
                row = construir_ejemplo_reescritura(texto, raw, rng=rng, genero=art["genero"], meta=meta)
                row["borrador"] = raw
            yield dict(row, id=fid)


def balancear(candidatos, campo, cuotas, bloqueadas, rng):
    """Distribuye la cuota de cada tarea por turnos entre fuentes con cupo."""
    grupos = defaultdict(lambda: defaultdict(list))
    for row in candidatos:
        grupos[row[campo]][row["meta"]["fuente"]].append(row)
    usados = set(bloqueadas)
    elegidos = []
    for tarea, cuota in cuotas.items():
        fuentes = []
        for fuente, filas in sorted(grupos[tarea].items()):
            rng.shuffle(filas)
            fuentes.append(deque(filas))
        rng.shuffle(fuentes)
        activos = deque(fuentes)
        n = 0
        while activos and n < cuota:
            cola = activos.popleft()
            row = cola.popleft()
            if cola:
                activos.append(cola)
            llaves = claves(row)
            if usados.isdisjoint(llaves):
                usados.update(llaves)
                elegidos.append(row)
                n += 1
        if n < cuota:
            raise ValueError(f"Solo hay {n}/{cuota} ejemplos elegibles para {tarea}")
    rng.shuffle(elegidos)
    return elegidos


def curar_sft(rows, chat):
    for row in rows:
        if row["tarea"] == ANCLA:
            if not validar_ancla(row):
                continue
        elif not prosa_limpia(row["messages"][-1]["content"]):
            continue
        if any(detectar_unicode_invisible(m["content"])["total"] for m in row["messages"]):
            continue
        try:
            secuencia_respuesta(chat, row, 2048)
        except ValueError as exc:
            if "excede" in str(exc) or "Offset de prompt desalineado" in str(exc):
                continue
            raise
        yield row


def pares(datos, split, sft, originales, tok):
    candidatos = list(leer(datos / f"dpo_v1/{split}.jsonl"))
    for row in sft:
        if row["tarea"] == REESC:
            candidatos.append(dict(id=f"dpo:{split}:{row['id']}", messages=row["messages"][:-1],
                                   chosen=row["messages"][-1]["content"], rejected=row["borrador"],
                                   source_type="sloppy", tarea=REESC, meta=row["meta"]))
    for par in candidatos:
        w, l = par["chosen"], par["rejected"]
        if not l.strip() or huella(w) == huella(l) or detectar_unicode_invisible(l)["total"]:
            continue
        if any(detectar_unicode_invisible(m["content"])["total"] for m in par["messages"]):
            continue
        if par["tarea"] == ANCLA:
            original = originales.get(par["meta"]["id"])
            if not original or original["tarea"] != ANCLA or w != original["messages"][-1]["content"]:
                continue
            if par["messages"] != original["messages"][:-1] or detectar_unicode_invisible(w)["total"] or not validar_ancla(original):
                continue
            intento = dict(original, messages=[*par["messages"], {"role": "assistant", "content": l}])
            if validar_ancla(intento):
                continue
            motivo = "incumple_ancla"
        else:
            if not prosa_limpia(w):
                continue
            if calidad(l)[0] > calidad(w)[0]:
                motivo = "mayor_slop"
            elif NEGATIVA.match(l):
                motivo = "negativa_explicita"
            else:
                continue
        try:
            tokenizar_par(tok, par, 2048)
        except ValueError as exc:
            if "excede" in str(exc) or "Offset de prompt desalineado" in str(exc):
                continue
            raise
        yield dict(par, criterio=motivo)


def llaves_de(filas):
    return {llave for row in filas for llave in claves(row)}


def cuotas_sft(n, perfil):
    if perfil == "balanceado":
        prosa = round(n * .45)
        return {BRIEF: prosa, REESC: prosa, ANCLA: n - 2 * prosa}
    # v2: priorizar reescrituras que preservan hechos (70%) para eliminar alucinación de datos,
    # mantener 18% briefs de prosa limpia y 12% anclas de formato/restricciones.
    reesc = round(n * .70)
    ancla = round(n * .12)
    return {REESC: reesc, BRIEF: n - reesc - ancla, ANCLA: ancla}


def construir(args):
    rng = random.Random(args.seed)
    d = args.datos
    tok = sin_razonamiento(load_tokenizer(args.tokenizer))
    chat = ChatDataset([], tok, mask_prompt=True)
    train = list(leer(d / "sft_v1/train.jsonl"))
    valid = list(leer(d / "sft_v1/valid.jsonl"))
    test = llaves_de(leer(d / "eval/test_sft.jsonl"))
    # Protege también los artículos de test/valid que la síntesis v1 descartó.
    reservados = {}
    for split in ("test", "valid"):
        reservados[split] = {(k,v) for r in leer(d / f"limpio/{split}.jsonl")
                             for k,v in (("id", r["id"]), ("target", huella(r["texto"])))}
    test.update(reservados["test"])
    holdout = test | reservados["valid"] | llaves_de(valid)
    extra = list(desde_cache(d, {(r["id"], r["tarea"]) for r in train}, args.seed))
    n_valid = 160 if args.perfil == "balanceado" else 120
    sft = {
        "valid": balancear(curar_sft(valid, chat), "tarea", cuotas_sft(n_valid, args.perfil), test, rng),
        "train": balancear(curar_sft(train + extra, chat), "tarea", cuotas_sft(args.n_sft, args.perfil), holdout, rng),
    }
    dpo = {}
    for split, originales, cuotas, bloqueo in [
        ("valid", valid, {"constraint": 2, "on_policy": 22, "sloppy": 8}, test),
        ("train", train, {"constraint": 12, "on_policy": 168, "sloppy": 60}, holdout),
    ]:
        candidatos = pares(d, split, sft[split], {r["id"]: r for r in originales}, tok)
        dpo[split] = balancear(candidatos, "source_type", cuotas, bloqueo | llaves_de(dpo.get("valid", [])), rng)
    training = llaves_de(sft["train"] + dpo["train"])
    if training & (test | llaves_de(sft["valid"] + dpo["valid"])):
        raise ValueError("Solapamiento entre entrenamiento y evaluación")
    return {"sft_v2": sft, "dpo_v2": dpo}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--datos", type=Path, default=Path("datos"))
    p.add_argument("--salida", type=Path, help="Directorio padre de sft_v2 y dpo_v2 (por defecto --datos)")
    p.add_argument("--tokenizer", type=Path, default=Path("modelos/qwen3.5-9b"))
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--n-sft", type=int, default=1800)
    p.add_argument("--perfil", choices=("balanceado", "fidelidad"),
                   help="45/45/10 o 70/18/12. El piloto de 1200 usa fidelidad por defecto.")
    args = p.parse_args()
    if args.perfil is None:
        args.perfil = "fidelidad" if args.n_sft == 1200 else "balanceado"
    if args.n_sft < 10:
        p.error("--n-sft debe ser al menos 10")
    datasets = construir(args)
    out = args.salida or args.datos
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as temp:
        for nombre, splits in datasets.items():
            stage = Path(temp) / nombre
            stage.mkdir()
            for split, rows in splits.items():
                path = stage / f"{split}.jsonl"
                with path.open("w", encoding="utf-8") as f:
                    for row in rows:
                        print(json.dumps(row, ensure_ascii=False, allow_nan=False), file=f)
                print(nombre, split, len(rows), dict(Counter(r.get("source_type", r["tarea"]) for r in rows)),
                      hashlib.sha256(path.read_bytes()).hexdigest())
                dest = out / nombre
                if dest.exists() and (not (dest / path.name).is_file() or path.read_bytes() != (dest / path.name).read_bytes()):
                    raise FileExistsError(f"Datos diferentes en {dest}; usa --salida para otra receta")
        for nombre in datasets:
            if not (out / nombre).exists():
                (Path(temp) / nombre).rename(out / nombre)


if __name__ == "__main__":
    main()
