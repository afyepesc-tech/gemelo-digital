"""Paso 2.3: genera muchos escenarios de simulacion y los guarda en MongoDB.

Cada escenario es una simulacion independiente con su propia semilla, demanda y fallas.
Grupos de escenarios:
  - normal   (10 %): sin fallas. Sirve para entrenar el detector de anomalias solo con trafico normal.
  - no_visto (10 %): incluye la falla 'lentitud_pasarela', que no se usa al entrenar (hipotesis H2).
  - estandar (80 %): fallas de latencia, errores y saturacion.

Colecciones en MongoDB:
  escenarios   -> un documento por escenario (parametros y resumen)
  telemetry    -> un documento por ventana de 1 minuto (variables + etiquetas)
  fallas       -> catalogo de las fallas inyectadas (inicio, fin, tipo, severidad)
  request_logs -> solicitudes individuales, solo de los primeros escenarios (muestra), para no llenar el disco

Uso (desde la raiz del proyecto):
    python -m simulador.generar_escenarios --escenarios 4             # prueba rapida
    python -m simulador.generar_escenarios --escenarios 120 --reiniciar
    python -m simulador.generar_escenarios --escenarios 4 --sin-mongo # solo CSV, sin base de datos
"""
import argparse
import json
import os
import random
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import pandas as pd

from simulador.agregacion import a_ventanas, etiquetar, resumen, tabla_fallas
from simulador.config import PARAMS_BASE
from simulador.fallas import TIPO_NO_VISTO, TIPOS_ENTRENAMIENTO, programar_fallas
from simulador.plataforma import PlataformaPagos

SEMILLA_MAESTRA = 2026


def definir_escenario(i, dias):
    """Arma los parametros del escenario i de forma reproducible."""
    rng = random.Random(SEMILLA_MAESTRA * 10_000 + i)
    if i % 10 == 0:
        grupo, tipos = "normal", None
    elif i % 10 == 1:
        grupo, tipos = "no_visto", TIPOS_ENTRENAMIENTO + [TIPO_NO_VISTO]
    else:
        grupo, tipos = "estandar", TIPOS_ENTRENAMIENTO

    # 1 de cada 10 escenarios empieza en un dia de quincena para tener suficientes dias de alta demanda
    if i % 10 == 2:
        dia_inicio = rng.choice(PARAMS_BASE["dias_quincena"])
    else:
        dia_inicio = rng.randint(1, 30)

    params = {"tasa_pico_por_min": round(PARAMS_BASE["tasa_pico_por_min"] * rng.uniform(0.8, 1.2), 1)}

    fallas = []
    if grupo != "normal":
        rng_f = random.Random(SEMILLA_MAESTRA * 20_000 + i)
        fallas = programar_fallas(rng_f, dias, tipos=tipos)
        if grupo == "no_visto" and not any(f["tipo"] == TIPO_NO_VISTO for f in fallas) and fallas:
            fallas[0]["tipo"] = TIPO_NO_VISTO  # garantiza al menos una falla no vista
            fallas[0]["severidad"] = round(rng_f.uniform(4.0, 10.0), 3)

    return {
        "id_simulacion": f"esc_{i:04d}",
        "indice": i,
        "grupo": grupo,
        "semilla": SEMILLA_MAESTRA + i,
        "dias": dias,
        "dia_inicio": dia_inicio,
        "params": params,
        "fallas": fallas,
    }


def correr_escenario(esc, guardar_solicitudes):
    """Se ejecuta en un proceso aparte. Devuelve todo listo para guardar."""
    t0 = time.time()
    plataforma = PlataformaPagos(esc["id_simulacion"], semilla=esc["semilla"], dias=esc["dias"],
                                 dia_inicio=esc["dia_inicio"], params=esc["params"], fallas=esc["fallas"])
    df_sol, df_mon = plataforma.simular()
    v = etiquetar(a_ventanas(df_sol, df_mon, plataforma), esc["fallas"])
    v.insert(1, "grupo", esc["grupo"])
    cat = tabla_fallas(esc["fallas"], esc["id_simulacion"])

    solicitudes = None
    if guardar_solicitudes:
        solicitudes = df_sol.assign(id_simulacion=esc["id_simulacion"])
        solicitudes["t_llegada"] = solicitudes["t_llegada"].round(3)
        solicitudes["latencia_ms"] = solicitudes["latencia_ms"].round(2)

    meta = {k: esc[k] for k in ["id_simulacion", "indice", "grupo", "semilla", "dias", "dia_inicio", "params"]}
    meta["n_fallas"] = len(esc["fallas"])
    meta["tipos_falla"] = sorted({f["tipo"] for f in esc["fallas"]})
    meta["resumen"] = resumen(df_sol, v)
    meta["minutos_incidente"] = int(v["incidente_actual"].sum())
    meta["segundos_ejecucion"] = round(time.time() - t0, 1)
    return meta, v, cat, solicitudes


def a_documentos(df):
    """DataFrame -> lista de diccionarios con tipos nativos (NaN -> null) para MongoDB."""
    return json.loads(df.to_json(orient="records"))


def conectar_mongo():
    from dotenv import load_dotenv
    from pymongo import ASCENDING, MongoClient

    load_dotenv()
    uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    nombre = os.getenv("MONGO_DB", "gemelo_digital")
    cliente = MongoClient(uri, serverSelectionTimeoutMS=3000)
    cliente.server_info()  # falla aqui si MongoDB no esta disponible
    db = cliente[nombre]
    db.telemetry.create_index([("id_simulacion", ASCENDING), ("minuto", ASCENDING)], unique=True)
    db.fallas.create_index([("id_simulacion", ASCENDING), ("id_falla", ASCENDING)], unique=True)
    db.escenarios.create_index("id_simulacion", unique=True)
    db.request_logs.create_index([("id_simulacion", ASCENDING), ("t_llegada", ASCENDING)])
    return db


def guardar_mongo(db, meta, v, cat, solicitudes):
    ide = meta["id_simulacion"]
    # Si el escenario ya existia se reemplaza, asi el script se puede correr varias veces
    for col in ("telemetry", "fallas", "request_logs", "escenarios"):
        db[col].delete_many({"id_simulacion": ide})
    db.escenarios.insert_one(dict(meta))
    db.telemetry.insert_many(a_documentos(v), ordered=False)
    if len(cat):
        db.fallas.insert_many(a_documentos(cat), ordered=False)
    if solicitudes is not None:
        docs = a_documentos(solicitudes)
        for k in range(0, len(docs), 50_000):
            db.request_logs.insert_many(docs[k:k + 50_000], ordered=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--escenarios", type=int, default=120)
    ap.add_argument("--dias", type=int, default=1, help="dias simulados por escenario")
    ap.add_argument("--procesos", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--muestra-logs", type=int, default=1, help="escenarios cuyos logs individuales se guardan")
    ap.add_argument("--reiniciar", action="store_true", help="borra las colecciones antes de generar")
    ap.add_argument("--sin-mongo", action="store_true", help="no usa MongoDB, solo guarda CSV")
    args = ap.parse_args()

    db = None
    if not args.sin_mongo:
        db = conectar_mongo()
        if args.reiniciar:
            for col in ("telemetry", "fallas", "request_logs", "escenarios"):
                db[col].delete_many({})
            print("Colecciones reiniciadas.")

    escenarios = [definir_escenario(i, args.dias) for i in range(args.escenarios)]
    print(f"Generando {len(escenarios)} escenarios de {args.dias} dia(s) con {args.procesos} procesos...")

    t0 = time.time()
    todas_v, todas_f, metas = [], [], []
    with ProcessPoolExecutor(max_workers=args.procesos) as pool:
        futuros = [pool.submit(correr_escenario, e, e["indice"] < args.muestra_logs) for e in escenarios]
        for n, fut in enumerate(as_completed(futuros), start=1):
            meta, v, cat, sol = fut.result()
            if db is not None:
                guardar_mongo(db, meta, v, cat, sol)
            todas_v.append(v); todas_f.append(cat); metas.append(meta)
            print(f"  [{n:>3}/{len(escenarios)}] {meta['id_simulacion']} {meta['grupo']:<9} "
                  f"fallas={meta['n_fallas']}  incidente={meta['minutos_incidente']:>3} min  "
                  f"({meta['segundos_ejecucion']} s)")

    tel = pd.concat(todas_v, ignore_index=True).sort_values(["id_simulacion", "minuto"])
    fal = pd.concat(todas_f, ignore_index=True)
    os.makedirs("datos", exist_ok=True)
    tel.to_csv(os.path.join("datos", "telemetria.csv"), index=False)
    fal.to_csv(os.path.join("datos", "fallas.csv"), index=False)

    print("=" * 70)
    print(f" RESUMEN DEL DATASET  ({time.time() - t0:.0f} s)")
    print("=" * 70)
    print(f" Escenarios: {len(metas)}   Ventanas de 1 min: {len(tel):,}   Fallas inyectadas: {len(fal)}")
    print(f" incidente_actual = 1: {tel['incidente_actual'].mean() * 100:.2f} %   "
          f"incidente_5min = 1: {tel['incidente_5min'].mean() * 100:.2f} %")
    print(f" Ventanas en dia de quincena: {tel['es_quincena'].mean() * 100:.1f} %")
    print("-" * 70)
    print(" Escenarios por grupo:")
    print(pd.Series([m["grupo"] for m in metas]).value_counts().to_string())
    if len(fal):
        print("-" * 70)
        print(" Fallas por tipo (cantidad y duracion media en min):")
        print(fal.groupby("tipo")["duracion_min"].agg(["count", "mean"]).round(1).to_string())
    if db is not None:
        print("-" * 70)
        print(" Documentos en MongoDB:")
        for col in ("escenarios", "telemetry", "fallas", "request_logs"):
            print(f"   {col:<13} {db[col].count_documents({}):>10,}")
    print("-" * 70)
    print(" Copia en CSV: datos/telemetria.csv | datos/fallas.csv")


if __name__ == "__main__":
    main()
