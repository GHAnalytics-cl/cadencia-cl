"""Compara el revisor local y los dictámenes guardados de lectores sin clave."""
import argparse
import importlib.util
import json
from collections import Counter
from pathlib import Path
import sys

from contrastes_v7 import evaluar

RAIZ = Path(__file__).resolve().parents[1]
BASE = RAIZ / "datos/eval/skill"
sys.path.insert(0, str(RAIZ / "src"))
from cadencia_cl.revisar_cli import _cargar_revisor, _cargar_script


def leer(ruta):
    filas = list(map(json.loads, ruta.read_text(encoding="utf-8").splitlines()))
    registros = {f["id"]: f for f in filas}
    if not filas or len(registros) != len(filas):
        raise ValueError(f"Archivo vacío o IDs repetidos en {ruta}")
    return registros


def lectores(casos, lecturas):
    """Reconstruye el dictamen. La huella de cada insumo se verifica contra el lote original."""
    cotejo = _cargar_script("cotejo")
    esperados = {(k, variante) for k in casos for variante in ("correcto", "incorrecto")}
    vistos = set()
    resultados = {}
    por_lote = Counter()
    abstenciones = Counter(correcto=0, incorrecto=0)
    for fila in lecturas.values():
        k, variante = fila["par"], fila["variante"]
        if (k, variante) not in esperados or (k, variante) in vistos:
            raise ValueError("Par ausente o repetido")
        vistos.add((k, variante))
        fuente, texto = casos[k]["pauta"], casos[k][variante]
        lote = fila["lote"]
        if type(lote) is not int:
            raise ValueError("Identificador de lote inválido")
        por_lote[lote, variante] += 1
        par = resultados.setdefault(k, {})
        if any(lote == v["lote"] for v in par.values()):
            raise ValueError("El mismo lector recibió las dos variantes")
        r = cotejo.validar(texto, fuente, None, fila["dictamen"])
        abstenciones[variante] += int(bool(r["conteo"]["sin_respaldo"]))
        par[variante] = {"lote": lote, "problema": bool(r["conteo"]["problema"]),
                         "limpio": r["estado"] == "sin_objeciones"}
    if vistos != esperados or por_lote != {(i, v): len(casos) // 4 for i in range(4) for v in ("correcto", "incorrecto")}:
        raise ValueError("Lotes incompletos o desequilibrados")
    resumen = Counter()
    for par in resultados.values():
        alerta, falsa = par["incorrecto"]["problema"], not par["correcto"]["limpio"]
        resumen.update(pares=1, detectados=int(alerta), falsas_alarmas=int(falsa),
                       discriminados=int(alerta and not falsa))
    return dict(resumen, abstenciones=abstenciones)


def fuentes_largas(casos, rv):
    """Inserta la pauta entre cuatro pautas ajenas. Respeta el orden del archivo."""
    filas = list(casos.values())
    salida = {}
    for nombre, separador in (("parrafos", "\n"), ("continuo", " ")):
        extendidas = [dict(f, pauta=separador.join(filas[(i + j) % len(filas)]["pauta"]
                                                  for j in range(-2, 3)))
                      for i, f in enumerate(filas)]
        salida[nombre] = evaluar(extendidas, rv)
    return salida


def reportajes(rv, carpeta):
    """Cuenta alertas por texto y sus cuatro piezas. No hay clave de verdad."""
    muestras = [
        (BASE / "bench_v71_12.jsonl", BASE / "piloto-v71/evidencia.jsonl", 12, ("v7", "v7.1")),
        (BASE / "bench_v7_reserva_24.jsonl", carpeta / "reportajes-v7.jsonl", 24, ("reserva24",)),
    ]
    salida = {}
    for banco, archivo, n, versiones in muestras:
        pautas, textos = leer(banco), leer(archivo)
        if len(textos) != n or textos.keys() != pautas.keys():
            raise ValueError(f"Reportajes incompletos o sin pauta en {archivo}")
        for v in versiones:
            conteos = {}
            for k, fila in textos.items():
                pieza = fila if v == "reserva24" else fila[v]["texto"]
                capas = {c: pieza[c] for c in ("titulo", "bajada", "resumen", "grafico")}
                r = rv.revisar(pieza["output"], genero="reportaje_datos", pauta=pautas[k]["user"], capas=capas)
                conteos[k] = len(r["alertas_fidelidad"])
            salida[v] = {"textos": n, "alertas": sum(conteos.values()), "por_texto": conteos}
    return salida


def ejecutar(rv, carpeta):
    banco = leer(carpeta / "pares.jsonl")
    familias = ("unidad", "universo", "negacion", "fecha", "atribucion", "estado")
    if Counter(c["familia"] for c in banco.values()) != {k: 8 for k in familias}:
        raise ValueError("Se esperaban ocho pares por familia")
    transferencia = [f for modelo in ("opus56", "neon4")
                     for f in leer(BASE / f"transferencia_v7_{modelo}.jsonl").values()]
    if len(transferencia) != 36 or len({c["pauta"] for c in banco.values()}) != 48:
        raise ValueError("Bancos incompletos o fuentes repetidas")
    if {c["pauta"] for c in transferencia} & {c["pauta"] for c in banco.values()}:
        raise ValueError("Fuente de transferencia repetida en la reserva")
    externo = leer(carpeta / "verificacion.jsonl")
    if Counter(c["familia"] for c in externo.values()) != {k: 6 for k in familias}:
        raise ValueError("Se esperaban seis pares externos por familia")
    previas = {f["pauta"] for f in [*transferencia, *banco.values()]}
    if len({f["pauta"] for f in externo.values()} - previas) != 36:
        raise ValueError("La verificación debe usar 36 fuentes nuevas")
    return {"desarrollo": evaluar(transferencia, rv),
            "verificacion": evaluar(externo.values(), rv),
            "fuentes_largas": fuentes_largas(externo, rv),
            "reportajes": reportajes(rv, carpeta),
            "reserva": evaluar(banco.values(), rv),
            "lectura_verificacion": lectores(externo, leer(carpeta / "lectura36.jsonl")),
            "lectura": lectores(banco, leer(carpeta / "dictamenes.jsonl"))}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--revisor", type=Path, help="Archivo Python local de confianza para comparar versiones.")
    a = p.parse_args()
    if a.revisor:
        spec = importlib.util.spec_from_file_location("revisor", a.revisor)
        rv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rv)
    else:
        rv = _cargar_revisor()
    print(json.dumps(ejecutar(rv, BASE / "piloto-v8"), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
