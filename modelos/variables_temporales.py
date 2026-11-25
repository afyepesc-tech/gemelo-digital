"""Hito 5, paso 5.1: construccion de variables temporales.

El primer modelo solo miraba el minuto actual. Aqui cada minuto recibe tambien informacion de los
minutos ANTERIORES, para que el modelo vea tendencias y pueda anticipar el incidente (hipotesis H1).

Regla para no hacer trampa: todas las variables usan solo el pasado y el presente del mismo escenario.
Nunca se mira el futuro, y los calculos se reinician en cada escenario.

Por cada senal (latencia p95, latencia media, tasa de error, uso del pool, cola, demanda):
  rezago_1        valor del minuto anterior
  cambio_1        diferencia frente al minuto anterior
  media_5/15      media movil de los ultimos 5 y 15 minutos
  pendiente_5     tendencia de los ultimos 5 minutos (pendiente de una recta)
  z_15            que tan lejos esta el valor actual de su media de 15 minutos (en desviaciones)
Ademas: hora como seno y coseno (las 23:59 quedan cerca de las 00:00) y demanda frente a la ultima hora.

Uso (desde la raiz del proyecto):
    python -m modelos.variables_temporales
Salida: datos/lake/oro/modelado_temporal/{entrenamiento,validacion,prueba,no_visto}.parquet
        modelos/artefactos/variables_temporales.json
"""
import json
import os
import time

import numpy as np
import pandas as pd

from modelos.datos import FORMATO, cargar, raiz

SENALES = ["latencia_p95", "latencia_media", "tasa_error", "uso_conexiones_bd", "longitud_cola", "solicitudes_por_min"]
LOG = {"latencia_p95", "latencia_media", "longitud_cola"}  # se trabajan en escala logaritmica por su cola larga
BASE = ["solicitudes_por_min", "latencia_media", "latencia_p95", "latencia_desv", "tasa_error",
        "longitud_cola", "uso_conexiones_bd", "hora", "es_quincena"]


def pendiente(serie, n):
    """Pendiente de la recta que mejor ajusta los ultimos n puntos (minimos cuadrados, ventana movil)."""
    t = pd.Series(np.arange(len(serie), dtype=float), index=serie.index)
    m_t, m_x = t.rolling(n, min_periods=2).mean(), serie.rolling(n, min_periods=2).mean()
    cov = (t * serie).rolling(n, min_periods=2).mean() - m_t * m_x
    var = (t * t).rolling(n, min_periods=2).mean() - m_t ** 2
    return (cov / var.replace(0, np.nan)).fillna(0)


def construir(df):
    partes = []
    for _, g in df.groupby("id_simulacion", sort=False):
        g = g.sort_values("minuto").copy()
        nuevas = {}
        for s in SENALES:
            x = np.log1p(g[s]) if s in LOG else g[s].astype(float)
            n = f"{s}"
            nuevas[f"{n}_rezago_1"] = x.shift(1).fillna(x)
            nuevas[f"{n}_cambio_1"] = x.diff().fillna(0)
            nuevas[f"{n}_media_5"] = x.rolling(5, min_periods=1).mean()
            m15, d15 = x.rolling(15, min_periods=1).mean(), x.rolling(15, min_periods=2).std()
            nuevas[f"{n}_media_15"] = m15
            nuevas[f"{n}_pendiente_5"] = pendiente(x, 5)
            nuevas[f"{n}_z_15"] = ((x - m15) / d15.replace(0, np.nan)).fillna(0).clip(-10, 10)
        nuevas["demanda_vs_hora"] = (g["solicitudes_por_min"] / g["solicitudes_por_min"].rolling(60, min_periods=1).mean()).fillna(1)
        nuevas["hora_sin"] = np.sin(2 * np.pi * (g["minuto"] % 1440) / 1440)
        nuevas["hora_cos"] = np.cos(2 * np.pi * (g["minuto"] % 1440) / 1440)
        partes.append(pd.concat([g, pd.DataFrame(nuevas, index=g.index)], axis=1))
    return pd.concat(partes).reset_index(drop=True)


def main():
    t0 = time.time()
    salida = os.path.join(raiz(), "datos", "lake", "oro", "modelado_temporal")
    os.makedirs(salida, exist_ok=True)
    for c in ["entrenamiento", "validacion", "prueba", "no_visto"]:
        d = construir(cargar(c))
        r = os.path.join(salida, f"{c}.{FORMATO}")
        d.to_parquet(r, index=False) if FORMATO == "parquet" else d.to_csv(r, index=False)
        print(f"  {c:<14} {len(d):>7,} filas x {d.shape[1]} columnas -> {r}")
    temporales = [col for col in d.columns if any(col.startswith(s + "_") for s in SENALES) and col not in BASE] + \
                 ["demanda_vs_hora", "hora_sin", "hora_cos"]
    variables = [v for v in BASE if v != "hora"] + temporales
    with open(os.path.join(raiz(), "modelos", "artefactos", "variables_temporales.json"), "w", encoding="utf-8") as fh:
        json.dump({"base": BASE, "temporales": temporales, "modelo_temporal": variables,
                   "nota": "Solo pasado y presente de cada escenario; sin mirar el futuro"}, fh, ensure_ascii=False, indent=2)
    print(f"Variables base: {len(BASE)} | temporales nuevas: {len(temporales)} | total para el modelo temporal: {len(variables)}")
    print(f"Tiempo: {time.time() - t0:.1f} s | lista en modelos/artefactos/variables_temporales.json")

    # Control de fuga: la primera fila de cada escenario no puede tener informacion de otro escenario
    primera = d.groupby("id_simulacion").head(1)
    assert (primera["latencia_p95_cambio_1"] == 0).all(), "Fuga: hay rezagos que cruzan escenarios"
    print("Control de fuga: los rezagos no cruzan de un escenario a otro -> OK")


if __name__ == "__main__":
    main()
