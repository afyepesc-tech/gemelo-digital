"""Respaldo y restauracion de la base de datos MongoDB del proyecto.

Exporta cada coleccion de la base `gemelo_digital` a un archivo JSON Lines comprimido (.jsonl.gz),
que se puede subir al repositorio. Usa el formato Extended JSON de MongoDB, asi que se conservan
los tipos de dato (fechas, ObjectId, enteros y decimales) y la restauracion queda identica.

Uso (desde la raiz del proyecto):
    python -m scripts.respaldo_mongo exportar
    python -m scripts.respaldo_mongo exportar --sin-logs        # sin request_logs (archivo mas liviano)
    python -m scripts.respaldo_mongo restaurar                  # agrega lo que falte
    python -m scripts.respaldo_mongo restaurar --reiniciar      # borra y carga todo de nuevo

Salida: datos/respaldo_mongo/<coleccion>.jsonl.gz + manifiesto.json
"""
import argparse
import gzip
import hashlib
import json
import os
import time
from datetime import datetime

from bson import json_util
from dotenv import load_dotenv
from pymongo import MongoClient

CARPETA = os.path.join("datos", "respaldo_mongo")
COLECCIONES = ["escenarios", "fallas", "telemetry", "request_logs"]
LOTE = 20_000


def conectar():
    load_dotenv()
    cliente = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"), serverSelectionTimeoutMS=3000)
    info = cliente.server_info()
    return cliente[os.getenv("MONGO_DB", "gemelo_digital")], info.get("version", "?")


def huella(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as fh:
        for bloque in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def exportar(sin_logs):
    db, version = conectar()
    os.makedirs(CARPETA, exist_ok=True)
    colecciones = [c for c in COLECCIONES if not (sin_logs and c == "request_logs")]
    manifiesto = {"fecha": datetime.now().isoformat(timespec="seconds"), "base": db.name,
                  "version_mongodb": version, "formato": "Extended JSON (relaxed), una linea por documento, gzip",
                  "colecciones": []}
    print(f"Exportando la base '{db.name}' (MongoDB {version}) a {CARPETA}")
    for col in colecciones:
        t0 = time.time()
        ruta = os.path.join(CARPETA, f"{col}.jsonl.gz")
        n = 0
        with gzip.open(ruta, "wt", encoding="utf-8", compresslevel=9) as fh:
            # Orden estable para que dos exportaciones de los mismos datos den el mismo contenido
            for doc in db[col].find({}, {"_id": 0}).sort([("$natural", 1)]):
                fh.write(json_util.dumps(doc, json_options=json_util.RELAXED_JSON_OPTIONS, ensure_ascii=False))
                fh.write("\n")
                n += 1
        mb = os.path.getsize(ruta) / 1e6
        manifiesto["colecciones"].append({"coleccion": col, "documentos": n, "archivo": os.path.basename(ruta),
                                          "megabytes": round(mb, 2), "sha256": huella(ruta),
                                          "indices": [i["key"] for i in db[col].list_indexes() if i["name"] != "_id_"]})
        print(f"  {col:<13} {n:>9,} documentos  {mb:>7.2f} MB  ({time.time() - t0:.1f} s)")
    with open(os.path.join(CARPETA, "manifiesto.json"), "w", encoding="utf-8") as fh:
        json.dump(manifiesto, fh, ensure_ascii=False, indent=2, default=str)
    total = sum(c["megabytes"] for c in manifiesto["colecciones"])
    print(f"Total: {total:.2f} MB | manifiesto: {CARPETA}/manifiesto.json")
    if any(c["megabytes"] > 50 for c in manifiesto["colecciones"]):
        print("AVISO: hay archivos de mas de 50 MB; GitHub los acepta hasta 100 MB, pero considera --sin-logs.")


def restaurar(reiniciar):
    db, version = conectar()
    with open(os.path.join(CARPETA, "manifiesto.json"), encoding="utf-8") as fh:
        manifiesto = json.load(fh)
    print(f"Restaurando en '{db.name}' (MongoDB {version}) el respaldo del {manifiesto['fecha']}")
    for c in manifiesto["colecciones"]:
        col, ruta = c["coleccion"], os.path.join(CARPETA, c["archivo"])
        if huella(ruta) != c["sha256"]:
            raise SystemExit(f"El archivo {ruta} no coincide con su huella SHA-256: el respaldo esta alterado o incompleto.")
        if reiniciar:
            db[col].drop()
        elif db[col].estimated_document_count() > 0:
            print(f"  {col:<13} ya tiene datos; se omite (usa --reiniciar para reemplazarla)")
            continue
        for clave in c.get("indices", []):
            db[col].create_index(list(clave.items()), unique=col in ("telemetry", "fallas", "escenarios"))
        t0, n, lote = time.time(), 0, []
        with gzip.open(ruta, "rt", encoding="utf-8") as fh:
            for linea in fh:
                lote.append(json_util.loads(linea))
                if len(lote) >= LOTE:
                    db[col].insert_many(lote, ordered=False); n += len(lote); lote = []
        if lote:
            db[col].insert_many(lote, ordered=False); n += len(lote)
        estado = "OK" if n == c["documentos"] else f"REVISAR (esperados {c['documentos']:,})"
        print(f"  {col:<13} {n:>9,} documentos  ({time.time() - t0:.1f} s)  {estado}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="accion", required=True)
    e = sub.add_parser("exportar"); e.add_argument("--sin-logs", action="store_true")
    r = sub.add_parser("restaurar"); r.add_argument("--reiniciar", action="store_true")
    args = ap.parse_args()
    exportar(args.sin_logs) if args.accion == "exportar" else restaurar(args.reiniciar)


if __name__ == "__main__":
    main()
