"""Archivo SIMULADO de la "Tienda La Esquina", una tienda de barrio colombiana inventada (paso V4b/V5).

No son datos reales ni de ningún negocio existente. Sirve para probar el módulo "Mi negocio" del portal
con un archivo parecido a lo que exporta un sistema de caja: varias filas por día (una por turno), con
cantidad y valor con "$" y miles con punto, separadas por ";".

Qué tiene la simulación (la "verdad", para comparar con lo que estima el portal):
  - 10 categorías, del 1 de enero de 2024 al 30 de noviembre de 2026 (35 meses, dos diciembres completos).
  - Patrón semanal: viernes y sábado venden más; el domingo se abre medio día (la panadería y la cerveza no
    bajan tanto). Cerrado el 1 de enero y el 25 de diciembre (esos días no tienen filas).
  - Calendario colombiano: pago de quincena, prima de junio y diciembre, Navidad, festivos y puentes, con un
    efecto distinto por categoría (EFECTOS).
  - Precios: suben cada enero (5,2 % en 2025 y 5,1 % en 2026) y el volumen crece 3 % al año.
  - El 1 de agosto de 2025 abre un supermercado de descuento a dos cuadras: abarrotes −10 % y aseo −8 %
    desde ese día. El modelo no lo sabe: lo va notando con los datos (sirve para hablar de los límites).

Uso (desde la raíz del proyecto):
    python -m ventas.ejemplo_tienda_esquina
Salida: docs/ejemplos/tienda_la_esquina_simulada.csv
"""
import os

import numpy as np
import pandas as pd

from ventas.calendario import calendario_colombia

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SALIDA = os.path.join(RAIZ, "docs", "ejemplos", "tienda_la_esquina_simulada.csv")
SEMILLA = 2026
DESDE, HASTA = "2024-01-01", "2026-11-30"

# Venta diaria promedio de 2024 (pesos) y precio promedio por unidad, para calcular la cantidad
CATEGORIAS = {
    "Abarrotes": (380_000, 4_200), "Lácteos y huevos": (170_000, 3_600), "Bebidas y gaseosas": (160_000, 2_900),
    "Cerveza y licores": (140_000, 3_800), "Panadería": (120_000, 1_100), "Aseo y hogar": (95_000, 6_500),
    "Frutas y verduras": (85_000, 2_400), "Carnes frías y embutidos": (75_000, 7_800),
    "Mecato y dulces": (70_000, 1_500), "Cigarrillos": (40_000, 900),
}
# lunes a domingo
SEMANA = {"normal": [0.92, 0.90, 0.95, 1.00, 1.18, 1.30, 0.75], "Panadería": [0.95, 0.92, 0.92, 0.95, 1.05, 1.15, 1.20],
          "Cerveza y licores": [0.70, 0.65, 0.75, 0.90, 1.55, 1.85, 1.10]}
# Efecto multiplicativo verdadero de cada fecha por categoría (lo que no aparece usa el valor "otras")
EFECTOS = {
    "pago_quincena": {"Abarrotes": 1.30, "Aseo y hogar": 1.40, "Carnes frías y embutidos": 1.25,
                      "Cerveza y licores": 1.35, "otras": 1.10},
    "prima": {"Cerveza y licores": 1.30, "Carnes frías y embutidos": 1.25, "Abarrotes": 1.15, "otras": 1.08},
    "temporada_navidad": {"Cerveza y licores": 1.80, "Panadería": 1.50, "Carnes frías y embutidos": 1.40,
                          "Abarrotes": 1.30, "Mecato y dulces": 1.30, "otras": 1.10},
    "festivo_co": {"Cerveza y licores": 1.40, "Panadería": 1.05, "otras": 0.85},
    "puente": {"Cerveza y licores": 1.25, "Mecato y dulces": 1.10, "otras": 1.00},
}
INFLACION = {2024: 1.0, 2025: 1.052, 2026: 1.052 * 1.051}
CRECIMIENTO_VOLUMEN = 0.03
COMPETENCIA = ("2025-08-01", {"Abarrotes": 0.90, "Aseo y hogar": 0.92})
TURNOS = {"Mañana": 0.38, "Tarde": 0.42, "Noche": 0.20}
TURNOS_DOMINGO = {"Mañana": 0.62, "Tarde": 0.38}          # el domingo cierra a las 2 p. m.
CERRADO = [(1, 1), (12, 25)]


def generar(desde=DESDE, hasta=HASTA, semilla=SEMILLA):
    """Ventas por día, turno y categoría (una fila por turno)."""
    rng = np.random.default_rng(semilla)
    fechas = pd.date_range(desde, hasta, freq="D")
    fechas = fechas[[(f.month, f.day) not in CERRADO for f in fechas]]
    cal = calendario_colombia(fechas, "D")
    anios = (fechas - fechas[0]).days / 365.25
    precio = np.array([INFLACION[f.year] for f in fechas])
    competencia = fechas >= pd.Timestamp(COMPETENCIA[0])
    filas = []
    for cat, (base, precio_unidad) in CATEGORIAS.items():
        semana = np.array(SEMANA.get(cat, SEMANA["normal"]))[fechas.day_of_week]
        mult = np.ones(len(fechas))
        for e, por_cat in EFECTOS.items():
            mult *= np.where(cal[e].to_numpy(), por_cat.get(cat, por_cat["otras"]), 1.0)
        mult *= np.where(competencia, COMPETENCIA[1].get(cat, 1.0), 1.0)
        dia = base * semana * mult * precio * (1 + CRECIMIENTO_VOLUMEN) ** anios * rng.lognormal(0, 0.15, len(fechas))
        for i, f in enumerate(fechas):
            turnos = TURNOS_DOMINGO if f.day_of_week == 6 else TURNOS
            partes = rng.dirichlet(np.array(list(turnos.values())) * 40)
            for (turno, _), parte in zip(turnos.items(), partes):
                valor = round(dia[i] * parte, -2)
                if valor <= 0:
                    continue
                cantidad = max(1, int(round(valor / (precio_unidad * precio[i]))))
                filas.append((f, turno, cat, cantidad, valor))
    df = pd.DataFrame(filas, columns=["fecha", "turno", "producto", "cantidad", "valor"])
    orden_turno = {t: k for k, t in enumerate(TURNOS)}
    return df.sort_values(["fecha", "turno", "producto"], key=lambda s: s.map(orden_turno) if s.name == "turno" else s)


def guardar(ruta=SALIDA):
    df = generar()
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    pesos = df["valor"].astype(int).map(lambda v: "$ " + f"{v:,}".replace(",", "."))
    out = pd.DataFrame({"Fecha": df["fecha"].dt.strftime("%d/%m/%Y"), "Turno": df["turno"], "Producto": df["producto"],
                        "Cantidad": df["cantidad"], "Valor venta": pesos})
    out.to_csv(ruta, sep=";", index=False, encoding="utf-8")
    return ruta, len(out), df


if __name__ == "__main__":
    ruta, n, df = guardar()
    print(f"Guardado: {ruta} ({n} filas, {os.path.getsize(ruta) / 1e6:.2f} MB, "
          f"venta total $ {df['valor'].sum() / 1e6:,.0f} millones)")
