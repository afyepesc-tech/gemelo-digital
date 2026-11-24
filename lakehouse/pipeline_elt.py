"""Paso 2.4: pipeline ELT y lakehouse con capas bronce, plata y oro.

ELT = Extraer -> Cargar (en bruto) -> Transformar
  1. Extraer: se leen las fuentes tal como estan (MongoDB del simulador y archivos del NAB).
  2. Cargar:  se guardan sin cambios en la capa BRONCE (copia fiel de la fuente, en Parquet).
  3. Transformar dentro del lago:
       PLATA: datos limpios y validados (tipos, rangos, duplicados, nulos, huecos, fechas).
       ORO:   tablas listas para analisis y modelos (telemetria, incidentes, KPIs de SLO, NAB).

Cada ejecucion deja un manifiesto (que se genero, cuantas filas, huella del archivo) y un
reporte de calidad, para tener trazabilidad del dato (gobernanza).

Uso (desde la raiz del proyecto):
    python -m lakehouse.pipeline_elt
    python -m lakehouse.pipeline_elt --desde-csv     # si MongoDB no esta disponible
"""
import argparse
import glob
import hashlib
import json
import os
import time
from datetime import datetime

import numpy as np
import pandas as pd

LAGO = os.path.join("datos", "lake")
NAB = os.path.join("datos", "NAB")
CARPETAS_NAB = ["realKnownCause", "realAWSCloudwatch"]
FORMATO = os.getenv("LAKE_FORMATO", "parquet")  # parquet en el proyecto (csv solo para pruebas)
FECHA_BASE = "2026-11-01"                        # mes de referencia para fechar los minutos simulados

calidad = []    # filas del reporte de calidad
manifiesto = []  # filas del manifiesto


# ----------------------------------------------------------------------------- utilidades
def ruta(capa, nombre):
    return os.path.join(LAGO, capa, f"{nombre}.{FORMATO}")


def escribir(df, capa, nombre, fuente):
    os.makedirs(os.path.join(LAGO, capa), exist_ok=True)
    r = ruta(capa, nombre)
    if FORMATO == "parquet":
        df.to_parquet(r, index=False)
    else:
        df.to_csv(r, index=False)
    with open(r, "rb") as fh:
        huella = hashlib.sha256(fh.read()).hexdigest()[:16]
    manifiesto.append({"capa": capa, "tabla": nombre, "filas": len(df), "columnas": df.shape[1],
                       "bytes": os.path.getsize(r), "sha256": huella, "fuente": fuente})
    print(f"   {capa:<7} {nombre:<22} {len(df):>10,} filas  {df.shape[1]:>3} col  -> {r}")


def leer(capa, nombre, **kw):
    r = ruta(capa, nombre)
    return pd.read_parquet(r) if FORMATO == "parquet" else pd.read_csv(r, **kw)


def regla(capa, tabla, chequeo, afectadas, accion):
    calidad.append({"capa": capa, "tabla": tabla, "chequeo": chequeo, "filas_afectadas": int(afectadas), "accion": accion})


# ----------------------------------------------------------------------------- 1-2. EXTRAER Y CARGAR (BRONCE)
def extraer_simulador(desde_csv):
    if desde_csv:
        tel = pd.read_csv(os.path.join("datos", "telemetria.csv"))
        fal = pd.read_csv(os.path.join("datos", "fallas.csv"))
        esc = (tel.groupby("id_simulacion")[["grupo"]].first().reset_index()
               .assign(dia_inicio=1, params="{}", resumen="{}"))
        logs = pd.DataFrame(columns=["id_simulacion", "t_llegada", "latencia_ms", "codigo", "operacion", "cola_al_llegar"])
        return tel, fal, esc, logs, "CSV (datos/)"

    from dotenv import load_dotenv
    from pymongo import MongoClient
    load_dotenv()
    db = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"), serverSelectionTimeoutMS=3000)[
        os.getenv("MONGO_DB", "gemelo_digital")]
    tel = pd.DataFrame(list(db.telemetry.find({}, {"_id": 0})))
    fal = pd.DataFrame(list(db.fallas.find({}, {"_id": 0})))
    esc = pd.DataFrame(list(db.escenarios.find({}, {"_id": 0})))
    logs = pd.DataFrame(list(db.request_logs.find({}, {"_id": 0})))
    # Los campos anidados (params, resumen, tipos_falla) se guardan como texto JSON en bronce
    for col in ["params", "resumen", "tipos_falla"]:
        if col in esc:
            esc[col] = esc[col].apply(lambda x: json.dumps(x, ensure_ascii=False))
    return tel, fal, esc, logs, "MongoDB"


def extraer_nab():
    with open(os.path.join(NAB, "labels", "combined_windows.json"), encoding="utf-8") as fh:
        ventanas = json.load(fh)
    partes = []
    for carpeta in CARPETAS_NAB:
        for r in sorted(glob.glob(os.path.join(NAB, "data", carpeta, "*.csv"))):
            df = pd.read_csv(r, dtype={"timestamp": str, "value": float})
            df.insert(0, "serie", os.path.basename(r).replace(".csv", ""))
            df.insert(0, "carpeta", carpeta)
            partes.append(df)
    series = pd.concat(partes, ignore_index=True)
    filas = [{"carpeta": k.split("/")[0], "serie": k.split("/")[1].replace(".csv", ""), "inicio": a, "fin": b}
             for k, lista in ventanas.items() if k.split("/")[0] in CARPETAS_NAB for a, b in lista]
    return series, pd.DataFrame(filas, columns=["carpeta", "serie", "inicio", "fin"])


def capa_bronce(desde_csv):
    print("\n[1/3] EXTRAER y CARGAR en BRONCE (copia fiel de las fuentes)")
    tel, fal, esc, logs, origen = extraer_simulador(desde_csv)
    escribir(tel, "bronce", "telemetry", origen)
    escribir(fal, "bronce", "fallas", origen)
    escribir(esc, "bronce", "escenarios", origen)
    escribir(logs, "bronce", "request_logs", origen)
    if os.path.isdir(NAB):
        series, ventanas = extraer_nab()
        escribir(series, "bronce", "nab_series", "NAB (GitHub numenta/NAB)")
        escribir(ventanas, "bronce", "nab_ventanas", "NAB (GitHub numenta/NAB)")
    else:
        print("   (No se encontro datos/NAB: se omite el dataset real)")
    return origen


# ----------------------------------------------------------------------------- 3a. TRANSFORMAR (PLATA)
RANGO_0_1 = ["tasa_error", "exito_transacciones", "uso_conexiones_bd"]
POSITIVAS = ["solicitudes_por_min", "latencia_media", "latencia_p95", "latencia_desv", "longitud_cola"]


def plata_telemetria():
    t = leer("bronce", "telemetry")
    esc = leer("bronce", "escenarios")
    n0 = len(t)

    # Duplicados por llave (escenario, minuto)
    dup = t.duplicated(["id_simulacion", "minuto"])
    regla("plata", "telemetria", "Duplicados por (id_simulacion, minuto)", dup.sum(), "Se elimina la copia")
    t = t[~dup].copy()

    # Tipos de dato
    for c in ["minuto", "dia", "hora", "es_quincena", "solicitudes_por_min", "incidente_actual", "incidente_5min", "id_falla"]:
        t[c] = pd.to_numeric(t[c], errors="coerce").astype("Int64")
    for c in RANGO_0_1 + POSITIVAS[1:]:
        t[c] = pd.to_numeric(t[c], errors="coerce").astype(float)
    t["grupo"] = t["grupo"].astype("category")
    t["tipo_falla"] = t["tipo_falla"].astype("category")

    # Rangos validos
    for c in RANGO_0_1:
        fuera = (t[c] < 0) | (t[c] > 1)
        regla("plata", "telemetria", f"{c} fuera de [0, 1]", fuera.sum(), "Se recorta al rango")
        t[c] = t[c].clip(0, 1)
    for c in POSITIVAS:
        neg = t[c] < 0
        regla("plata", "telemetria", f"{c} negativa", neg.sum(), "Se marca como nulo")
        t.loc[neg, c] = np.nan

    # Nulos: reglas de imputacion documentadas
    t["imputado"] = 0
    n = t["latencia_desv"].isna()
    regla("plata", "telemetria", "latencia_desv nula (minuto con 1 solicitud)", n.sum(),
          "Mediana del mismo escenario y hora")
    t["latencia_desv"] = t["latencia_desv"].fillna(
        t.groupby(["id_simulacion", "hora"])["latencia_desv"].transform("median"))
    t.loc[n, "imputado"] = 1
    n = t["exito_transacciones"].isna()
    regla("plata", "telemetria", "exito_transacciones nula (minuto sin pagos)", n.sum(), "1 - tasa_error")
    t["exito_transacciones"] = t["exito_transacciones"].fillna(1 - t["tasa_error"])
    t.loc[n, "imputado"] = 1
    for c in ["latencia_media", "latencia_p95", "longitud_cola", "uso_conexiones_bd", "tasa_error"]:
        n = t[c].isna()
        regla("plata", "telemetria", f"{c} nula", n.sum(), "Mediana del mismo escenario y hora")
        t[c] = t[c].fillna(t.groupby(["id_simulacion", "hora"])[c].transform("median"))
        t.loc[n, "imputado"] = 1

    # Fecha y hora "reales" del minuto (para series de tiempo y tableros)
    dia_ini = esc.set_index("id_simulacion")["dia_inicio"].astype(int)
    base = pd.Timestamp(FECHA_BASE)
    t["timestamp"] = (base + pd.to_timedelta(t["id_simulacion"].map(dia_ini) - 1, unit="D")
                      + pd.to_timedelta(t["minuto"].astype(int), unit="m"))

    # Completitud: cada escenario debe tener todos sus minutos
    incompletos = (t.groupby("id_simulacion")["minuto"].count() != t.groupby("id_simulacion")["minuto"].max() + 1).sum()
    regla("plata", "telemetria", "Escenarios con minutos faltantes", incompletos, "Se reporta")
    regla("plata", "telemetria", "Filas de entrada -> salida", n0 - len(t), f"{n0:,} -> {len(t):,}")

    t = t.sort_values(["id_simulacion", "minuto"]).reset_index(drop=True)
    escribir(t, "plata", "telemetria", "bronce.telemetry")
    return t


def plata_fallas():
    f = leer("bronce", "fallas")
    dup = f.duplicated(["id_simulacion", "id_falla"])
    regla("plata", "fallas", "Duplicados por (id_simulacion, id_falla)", dup.sum(), "Se elimina la copia")
    f = f[~dup].copy()
    invalida = f["fin_min"] <= f["inicio_min"]
    regla("plata", "fallas", "Fallas con fin <= inicio", invalida.sum(), "Se eliminan")
    f = f[~invalida]
    f["con_precursor"] = (f["precursor_min"] > 0).astype(int)
    escribir(f, "plata", "fallas", "bronce.fallas")
    return f


def plata_logs():
    lg = leer("bronce", "request_logs")
    if lg.empty:
        return lg
    lg["codigo"] = lg["codigo"].astype(int)
    lg["clase_codigo"] = (lg["codigo"] // 100).astype(str) + "xx"
    lg["error_servidor"] = (lg["codigo"] >= 500).astype(int)
    lg["minuto"] = (lg["t_llegada"] // 60).astype(int)
    neg = lg["latencia_ms"] < 0
    regla("plata", "request_logs", "Latencia negativa", neg.sum(), "Se eliminan")
    lg = lg[~neg]
    escribir(lg, "plata", "request_logs", "bronce.request_logs")
    return lg


def plata_nab():
    if not os.path.exists(ruta("bronce", "nab_series")):
        return None
    s = leer("bronce", "nab_series")
    v = leer("bronce", "nab_ventanas")
    s["timestamp"] = pd.to_datetime(s["timestamp"])
    s = s.dropna(subset=["timestamp"])
    nulos = s["value"].isna().sum()
    regla("plata", "nab", "Valores nulos", nulos, "Se tratan como hueco")

    dup = s.duplicated(["carpeta", "serie", "timestamp"])
    regla("plata", "nab", "Marcas de tiempo duplicadas", dup.sum(), "Se promedian en un solo punto")
    s = s.groupby(["carpeta", "serie", "timestamp"], as_index=False)["value"].mean()

    partes, huecos_tot, interp_tot = [], 0, 0
    for (carpeta, serie), d in s.groupby(["carpeta", "serie"]):
        d = d.set_index("timestamp").sort_index()
        paso = d.index.to_series().diff().median()
        malla = pd.date_range(d.index.min(), d.index.max(), freq=paso)
        d = d.reindex(malla)
        faltante = d["value"].isna()
        huecos_tot += int(faltante.sum())
        # Huecos cortos (hasta 3 puntos seguidos) se interpolan; los largos quedan marcados
        bloque = (faltante != faltante.shift()).cumsum()
        largo = faltante.groupby(bloque).transform("sum")
        interp = d["value"].interpolate(limit_area="inside")
        d["value_limpio"] = d["value"].where(~(faltante & (largo <= 3)), interp)
        interp_tot += int((faltante & d["value_limpio"].notna()).sum())
        d["hueco"] = d["value_limpio"].isna().astype(int)
        d["interpolado"] = (faltante & d["value_limpio"].notna()).astype(int)
        d["carpeta"], d["serie"] = carpeta, serie
        d["frecuencia_min"] = paso / pd.Timedelta(minutes=1)
        d["anomalia"] = 0
        for _, w in v[(v["carpeta"] == carpeta) & (v["serie"] == serie)].iterrows():
            d.loc[pd.Timestamp(w["inicio"]):pd.Timestamp(w["fin"]), "anomalia"] = 1
        partes.append(d.rename_axis("timestamp").reset_index())
    regla("plata", "nab", "Puntos faltantes en la malla regular", huecos_tot, "Se crea el punto vacio")
    regla("plata", "nab", "Puntos interpolados (huecos <= 3 puntos)", interp_tot, "Interpolacion lineal")
    out = pd.concat(partes, ignore_index=True)
    regla("plata", "nab", "Puntos que quedan como hueco largo", out["hueco"].sum(), "Se marcan (hueco = 1)")
    out = out[["carpeta", "serie", "timestamp", "value", "value_limpio", "interpolado", "hueco", "frecuencia_min", "anomalia"]]
    escribir(out, "plata", "nab", "bronce.nab_series + bronce.nab_ventanas")
    return out


# ----------------------------------------------------------------------------- 3b. TRANSFORMAR (ORO)
def oro(t, f, nab):
    # 1. Tabla analitica por minuto (base de todos los modelos)
    escribir(t, "oro", "telemetria_minuto", "plata.telemetria")

    # 2. Un registro por incidente (para clustering, reglas de asociacion y recomendacion)
    filas = []
    tg = t.set_index(["id_simulacion", "minuto"]).sort_index()
    for _, r in f.iterrows():
        ini, fin = int(np.floor(r["inicio_min"])), int(np.ceil(r["fin_min"]))
        try:
            z = tg.loc[r["id_simulacion"]]
        except KeyError:
            continue
        durante = z.loc[ini:fin - 1]
        antes = z.loc[max(0, ini - 5):ini - 1]
        fila = {"id_simulacion": r["id_simulacion"], "id_falla": r["id_falla"], "tipo": r["tipo"],
                "severidad": r["severidad"], "duracion_min": r["duracion_min"], "con_precursor": r["con_precursor"],
                "hora_inicio": int(z.loc[ini, "hora"]) if ini in z.index else np.nan,
                "es_quincena": int(z.loc[ini, "es_quincena"]) if ini in z.index else np.nan}
        for c in ["latencia_p95", "tasa_error", "uso_conexiones_bd", "longitud_cola", "solicitudes_por_min"]:
            fila[f"{c}_max"] = durante[c].max()
            fila[f"{c}_media"] = durante[c].mean()
            fila[f"{c}_previo"] = antes[c].mean() if len(antes) else np.nan
        filas.append(fila)
    escribir(pd.DataFrame(filas), "oro", "incidentes", "plata.telemetria + plata.fallas")

    # 3. KPIs de SLO por escenario (vista BI: lo que paso)
    t = t.assign(errores=t["tasa_error"] * t["solicitudes_por_min"])
    g = t.groupby("id_simulacion")
    kpi = pd.DataFrame({
        "grupo": g["grupo"].first(),
        "solicitudes": g["solicitudes_por_min"].sum(),
        "disponibilidad_pct": 100 * (1 - g["errores"].sum() / g["solicitudes_por_min"].sum()),
        "minutos_cumplen_p95_pct": 100 * g["latencia_p95"].apply(lambda s: (s <= 800).mean()),
        "minutos_incidente": g["incidente_actual"].sum(),
        "n_fallas": f.groupby("id_simulacion").size(),
    }).fillna({"n_fallas": 0}).reset_index()
    # Presupuesto de error del dia con SLO 99,5 %: 0,5 % de las solicitudes
    kpi["presupuesto_error_usado_pct"] = 100 * (100 - kpi["disponibilidad_pct"]) / 0.5
    kpi["cumple_slo_disponibilidad"] = (kpi["disponibilidad_pct"] >= 99.5).astype(int)
    escribir(kpi, "oro", "kpi_slo_escenario", "plata.telemetria + plata.fallas")

    # 4. NAB listo para validar el detector de anomalias
    if nab is not None:
        escribir(nab[nab["hueco"] == 0].reset_index(drop=True), "oro", "nab_validacion", "plata.nab")


# ----------------------------------------------------------------------------- principal
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde-csv", action="store_true", help="leer el simulador desde datos/*.csv y no desde MongoDB")
    args = ap.parse_args()

    t0 = time.time()
    print("=" * 78)
    print(" PIPELINE ELT -> LAKEHOUSE (bronce / plata / oro)")
    print("=" * 78)
    origen = capa_bronce(args.desde_csv)

    print("\n[2/3] TRANSFORMAR a PLATA (limpieza y validacion)")
    t = plata_telemetria()
    f = plata_fallas()
    plata_logs()
    nab = plata_nab()

    print("\n[3/3] TRANSFORMAR a ORO (tablas listas para analisis y modelos)")
    oro(t, f, nab)

    duracion = round(time.time() - t0, 1)
    ejec = datetime.now().isoformat(timespec="seconds")
    with open(os.path.join(LAGO, "_manifiesto.json"), "w", encoding="utf-8") as fh:
        json.dump({"ejecucion": ejec, "origen_simulador": origen, "formato": FORMATO,
                   "segundos": duracion, "tablas": manifiesto}, fh, ensure_ascii=False, indent=2)
    cal = pd.DataFrame(calidad)
    cal.to_csv(os.path.join(LAGO, "_reporte_calidad.csv"), index=False)

    print("\n" + "=" * 78)
    print(" REPORTE DE CALIDAD")
    print("=" * 78)
    with pd.option_context("display.max_colwidth", 45, "display.width", 160):
        print(cal.to_string(index=False))
    print("-" * 78)
    resumen = pd.DataFrame(manifiesto).groupby("capa", sort=False).agg(tablas=("tabla", "count"),
                                                                          filas=("filas", "sum"), MB=("bytes", "sum"))
    resumen["MB"] = (resumen["MB"] / 1e6).round(2)
    print(" Resumen por capa:")
    print(resumen.to_string())
    print("-" * 78)
    print(f" Tiempo total: {duracion} s | Manifiesto: datos/lake/_manifiesto.json | Calidad: datos/lake/_reporte_calidad.csv")


if __name__ == "__main__":
    main()
