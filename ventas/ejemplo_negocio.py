"""Ejemplo SIMULADO de una tienda de barrio colombiana (paso V4).

No son datos reales: sirve para probar el portal sin tener un archivo propio y para comprobar que el
pronóstico recupera efectos que nosotros mismos pusimos (como en el gemelo digital del Monitoreo).

Ventas diarias en pesos de 5 categorías, del 1 de enero de 2025 al 30 de noviembre de 2026, con:
  - patrón semanal (más venta el viernes y el sábado; la panadería vende más el domingo),
  - crecimiento de 8 % al año y ruido lognormal,
  - efectos del calendario colombiano (los "verdaderos", guardados en EFECTOS_REALES).

Uso (desde la raíz del proyecto):
    python -m ventas.ejemplo_negocio
Salida: tablero/ejemplo_tienda_barrio.csv (lo usa el botón "Probar con el ejemplo" del portal)
"""
import os

import numpy as np
import pandas as pd

from ventas.calendario import calendario_colombia

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDA = os.path.join(RAIZ, "tablero", "ejemplo_tienda_barrio.csv")
SEMILLA = 42
DESDE, HASTA = "2025-01-01", "2026-11-30"
BASE = {"Abarrotes": 420_000, "Bebidas": 210_000, "Lácteos y huevos": 180_000, "Panadería": 150_000, "Aseo": 110_000}
SEMANA = [0.90, 0.90, 0.95, 1.00, 1.15, 1.30, 0.80]                 # lunes a domingo
SEMANA_PANADERIA = [0.90, 0.90, 0.90, 0.95, 1.05, 1.20, 1.25]
# Efecto multiplicativo verdadero de cada fecha, por categoría (1 = sin efecto)
EFECTOS_REALES = {
    "pago_quincena":     {"Abarrotes": 1.30, "Bebidas": 1.20, "Lácteos y huevos": 1.15, "Panadería": 1.05, "Aseo": 1.35},
    "prima":             {"Abarrotes": 1.20, "Bebidas": 1.25, "Lácteos y huevos": 1.10, "Panadería": 1.10, "Aseo": 1.15},
    "temporada_navidad": {"Abarrotes": 1.25, "Bebidas": 1.50, "Lácteos y huevos": 1.20, "Panadería": 1.40, "Aseo": 1.05},
    "festivo_co":        {"Abarrotes": 0.85, "Bebidas": 1.00, "Lácteos y huevos": 0.90, "Panadería": 1.10, "Aseo": 0.80},
    "puente":            {"Abarrotes": 1.00, "Bebidas": 1.20, "Lácteos y huevos": 1.00, "Panadería": 1.00, "Aseo": 1.00},
}


def generar(desde=DESDE, hasta=HASTA, semilla=SEMILLA):
    rng = np.random.default_rng(semilla)
    fechas = pd.date_range(desde, hasta, freq="D")
    cal = calendario_colombia(fechas, "D")
    anios = (fechas - fechas[0]).days / 365.25
    filas = []
    for cat, base in BASE.items():
        semana = np.array(SEMANA_PANADERIA if cat == "Panadería" else SEMANA)[fechas.day_of_week]
        mult = np.ones(len(fechas))
        for e, por_cat in EFECTOS_REALES.items():
            mult *= np.where(cal[e].to_numpy(), por_cat[cat], 1.0)
        ruido = rng.lognormal(0, 0.12, len(fechas))
        v = base * semana * mult * (1.08 ** anios) * ruido
        filas.append(pd.DataFrame({"fecha": fechas, "categoria": cat, "ventas": np.round(v, -2)}))
    return pd.concat(filas, ignore_index=True).sort_values(["fecha", "categoria"]).reset_index(drop=True)


def guardar(ruta=SALIDA):
    df = generar()
    # Como lo exportaría Excel en Colombia: punto y coma, fecha día/mes/año y pesos sin decimales
    out = df.assign(fecha=df["fecha"].dt.strftime("%d/%m/%Y"), ventas=df["ventas"].astype(int))
    out.to_csv(ruta, sep=";", index=False, encoding="utf-8")
    return ruta, len(out)


if __name__ == "__main__":
    ruta, n = guardar()
    print(f"Guardado: {ruta} ({n} filas)")
