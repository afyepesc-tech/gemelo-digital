"""Modulo Ventas, paso 1: ELT del dataset "Retail Data Analytics" (Kaggle, version del repositorio
github.com/maxiarmesto/retail_data_analytics).

Ventas semanales de 45 tiendas de una cadena de EE. UU. (anonimizada), por departamento, de febrero
de 2010 a octubre de 2012, con datos de contexto por tienda y semana (festivo, temperatura, precio del
combustible, IPC, desempleo y 5 columnas de descuentos). El repositorio del curso le agrego "trampas"
para practicar la limpieza: filas duplicadas, festivos vacios y tamanos de tienda borrados.

Capas (igual que el lakehouse del simulador):
  BRONCE  los 4 CSV tal cual, en Parquet, mas la huella SHA-256 de cada archivo.
  PLATA   ventas_semanal (en el formato minimo de ventas/formato.py), ventas_contexto, ventas_tiendas
          y ventas_usuarios_tiendas (los nombres de los usuarios se cambian por un codigo anonimo).
  ORO     ventas_modelado: una fila por tienda, departamento y semana con el contexto y la tienda
          unidos, lista para los modelos; y ventas_tienda_semana (total por tienda y semana).

Uso (desde la raiz del proyecto, con el entorno virtual activo):
    python -m ventas.etl                       # lee datos\\ventas\\retail_kaggle\\*.csv
    python -m ventas.etl --carpeta otra\\ruta
"""
import argparse
import hashlib
import json
import os
import time
from datetime import datetime

import pandas as pd

from ventas.formato import validar

LAGO = os.path.join("datos", "lake")
CARPETA = os.path.join("datos", "ventas", "retail_kaggle")
RESULTADOS = os.path.join("ventas", "resultados")
ARCHIVOS = ("sales", "features", "stores", "users")
URL_FUENTE = "https://github.com/maxiarmesto/retail_data_analytics (origen: kaggle.com/manjeetsingh/retaildataset)"


def huella(ruta):
    with open(ruta, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def nombre_festivo(fecha):
    """Los 4 festivos que marca el dataset, segun el mes de la semana."""
    return {2: "Super Bowl", 9: "Labor Day", 11: "Acción de Gracias", 12: "Navidad"}.get(fecha.month)


def limpiar(crudo):
    """Bronce -> plata. Recibe {nombre: DataFrame} y devuelve ({tabla: DataFrame}, reporte)."""
    s, f, t, u = (crudo[n] for n in ARCHIVOS)
    rep = {f"filas_{n}": len(crudo[n]) for n in ARCHIVOS}

    # --- contexto por tienda y semana (features.csv). Es la referencia de los festivos.
    ctx = pd.DataFrame({
        "tienda": f["Store"].astype(int), "fecha": pd.to_datetime(f["Date"], format="%d/%m/%Y"),
        "festivo": f["IsHoliday"].astype(str).str.lower().eq("true"),
        "temperatura_c": ((f["Temperature"] - 32) * 5 / 9).round(2),   # viene en grados Fahrenheit
        "combustible_usd_galon": f["Fuel_Price"], "ipc": f["CPI"], "desempleo_pct": f["Unemployment"]})
    for i in range(1, 6):
        ctx[f"descuento_{i}"] = f[f"MarkDown{i}"]
    rep["contexto_rango"] = [str(ctx["fecha"].min().date()), str(ctx["fecha"].max().date())]
    rep["contexto_ipc_nulo"] = int(ctx["ipc"].isna().sum())
    rep["contexto_descuentos_nulos_pct"] = round(float(ctx[[f"descuento_{i}" for i in range(1, 6)]].isna().mean().mean() * 100), 1)
    rep["descuentos_desde"] = str(ctx.loc[ctx["descuento_1"].notna(), "fecha"].min().date())

    # --- ventas (sales.csv)
    v = pd.DataFrame({"tienda": s["Store"].astype(int), "categoria": s["Dept"].astype(int),
                      "fecha": pd.to_datetime(s["Date"], format="%d/%m/%Y"), "ventas": s["Weekly_Sales"].astype(float),
                      "festivo_original": s["IsHoliday"]})
    rep["filas_duplicadas"] = int(v.duplicated(["tienda", "categoria", "fecha"]).sum())
    rep["duplicadas_identicas"] = bool(rep["filas_duplicadas"] == v.duplicated(["tienda", "categoria", "fecha", "ventas"]).sum())
    v = v.drop_duplicates(["tienda", "categoria", "fecha"])
    # Festivo vacio: se completa con el de features.csv (en las filas que si lo traen, coinciden en el 100 %)
    v = v.merge(ctx[["tienda", "fecha", "festivo"]], on=["tienda", "fecha"], how="left")
    con_dato = v["festivo_original"].notna()
    rep["festivo_vacio"] = int((~con_dato).sum())
    rep["festivo_inconsistente"] = int((v.loc[con_dato, "festivo_original"].astype(str).str.lower().eq("true")
                                        != v.loc[con_dato, "festivo"]).sum())
    v = v.drop(columns="festivo_original")
    v["categoria"] = v["categoria"].map(lambda d: f"Depto {d:02d}")
    v["tienda"] = v["tienda"].astype(str)
    v = validar(v)   # queda en el formato minimo
    v["tienda"] = v["tienda"].astype(int)
    rep["ventas_negativas"] = int((v["ventas"] < 0).sum())
    rep["ventas_cero"] = int((v["ventas"] == 0).sum())
    rep["filas_plata"] = len(v)
    rep["rango_fechas"] = [str(v["fecha"].min().date()), str(v["fecha"].max().date())]
    rep["semanas"] = int(v["fecha"].nunique())
    rep["tiendas"] = int(v["tienda"].nunique())
    rep["categorias"] = int(v["categoria"].nunique())
    n = v.groupby(["tienda", "categoria"]).size()
    rep["series"] = int(len(n))
    rep["series_completas"] = int((n == rep["semanas"]).sum())
    rep["semanas_festivas"] = sorted({str(d.date()) for d in v.loc[v["festivo"], "fecha"]})

    # --- tiendas (stores.csv): faltan 6 tamanos -> mediana de su tipo, marcado
    ti = pd.DataFrame({"tienda": t["Store"].astype(int), "tipo": t["Type"].astype(str), "tamano": t["Size"]})
    ti["tamano_imputado"] = ti["tamano"].isna()
    ti["tamano"] = ti["tamano"].fillna(ti.groupby("tipo")["tamano"].transform("median")).round().astype(int)
    rep["tamano_imputado"] = ti.loc[ti["tamano_imputado"], "tienda"].tolist()

    # --- usuarios (users.csv): nombre -> codigo anonimo; una fila por usuario y tienda
    ut = u.assign(usuario_id=u["users"].map(lambda x: hashlib.sha256(str(x).strip().lower().encode()).hexdigest()[:10]),
                  tienda=u["stores"].astype(str).str.split("-")).explode("tienda")
    ut = ut[["usuario_id", "tienda"]].assign(tienda=lambda x: x["tienda"].astype(int)).drop_duplicates()
    rep["usuarios"] = int(ut["usuario_id"].nunique())

    return {"ventas_semanal": v, "ventas_contexto": ctx, "ventas_tiendas": ti, "ventas_usuarios_tiendas": ut}, rep


def ejecutar(carpeta=CARPETA):
    t0 = time.perf_counter()
    for capa in ("bronce", "plata", "oro"):
        os.makedirs(os.path.join(LAGO, capa), exist_ok=True)
    os.makedirs(RESULTADOS, exist_ok=True)

    crudo, huellas = {}, {}
    for n in ARCHIVOS:
        r = os.path.join(carpeta, f"{n}.csv")
        huellas[n] = huella(r)
        crudo[n] = pd.read_csv(r, index_col=0)
        crudo[n].astype(str).to_parquet(os.path.join(LAGO, "bronce", f"ventas_{n}.parquet"))
        print(f"   bronce  ventas_{n:<22} {len(crudo[n]):>8,} filas")

    plata, rep = limpiar(crudo)
    for nombre, df in plata.items():
        df.to_parquet(os.path.join(LAGO, "plata", f"{nombre}.parquet"), index=False)
        print(f"   plata   {nombre:<28} {len(df):>8,} filas")

    modelado = (plata["ventas_semanal"].merge(plata["ventas_contexto"].drop(columns="festivo"), on=["tienda", "fecha"], how="left")
                .merge(plata["ventas_tiendas"], on="tienda", how="left"))
    tienda_semana = (plata["ventas_semanal"].groupby(["tienda", "fecha"], as_index=False)
                     .agg(ventas=("ventas", "sum"), festivo=("festivo", "max")))
    for nombre, df in (("ventas_modelado", modelado), ("ventas_tienda_semana", tienda_semana)):
        df.to_parquet(os.path.join(LAGO, "oro", f"{nombre}.parquet"), index=False)
        print(f"   oro     {nombre:<28} {len(df):>8,} filas")

    rep.update({"fuente": URL_FUENTE, "sha256": {n: h[:16] for n, h in huellas.items()},
                "generado": datetime.now().isoformat(timespec="seconds"), "duracion_s": round(time.perf_counter() - t0, 1)})
    with open(os.path.join(RESULTADOS, "v1_calidad.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=2)
    print(json.dumps({k: rep[k] for k in ("filas_plata", "filas_duplicadas", "festivo_vacio", "festivo_inconsistente",
                                          "ventas_negativas", "tamano_imputado", "series_completas")}, ensure_ascii=False))
    return plata, rep


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--carpeta", default=CARPETA)
    ejecutar(p.parse_args().carpeta)
