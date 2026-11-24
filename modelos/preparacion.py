"""Hito 3, paso 3.1: particion de los datos, escalado y analisis del desbalance.

Reglas para evitar fuga de datos:
  - Se parte por ESCENARIOS COMPLETOS, nunca por filas: los minutos de un mismo dia simulado estan
    muy relacionados entre si y, si quedaran repartidos, el modelo "veria" la prueba al entrenar.
  - El escalador y cualquier remuestreo (SMOTE) se ajustan SOLO con el conjunto de entrenamiento.
  - Los escenarios 'no_visto' (falla lentitud_pasarela) quedan aparte para probar la generalizacion.

Salidas:
  datos/lake/oro/modelado/{entrenamiento,validacion,prueba,no_visto}.parquet
  modelos/artefactos/particion.json   (que escenario quedo en cada conjunto, semilla y variables)
  modelos/artefactos/escalador.joblib (StandardScaler ajustado con entrenamiento)
  docs/evidencias/H3_01_particion.png

Uso (desde la raiz del proyecto):
    python -m modelos.preparacion
"""
import json
import os
import random

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_class_weight

FORMATO = os.getenv("LAKE_FORMATO", "parquet")
ORO = os.path.join("datos", "lake", "oro")
SALIDA = os.path.join(ORO, "modelado")
ARTEFACTOS = os.path.join("modelos", "artefactos")
SEMILLA = 42
PROPORCIONES = {"entrenamiento": 0.6, "validacion": 0.2, "prueba": 0.2}

# Variables del primer modelo: solo lo que se ve en el minuto actual (las temporales llegan en el hito 5).
# exito_transacciones se deja fuera porque es casi la misma informacion que tasa_error (Spearman -0,97).
VARIABLES = ["solicitudes_por_min", "latencia_media", "latencia_p95", "latencia_desv",
             "tasa_error", "longitud_cola", "uso_conexiones_bd", "hora", "es_quincena"]
OBJETIVO = "incidente_actual"
IDENTIFICADORES = ["id_simulacion", "grupo", "minuto", "timestamp", "tipo_falla", "id_falla", "incidente_5min"]


def leer(nombre):
    r = os.path.join(ORO, f"{nombre}.{FORMATO}")
    return pd.read_parquet(r) if FORMATO == "parquet" else pd.read_csv(r)


def escribir(df, nombre):
    os.makedirs(SALIDA, exist_ok=True)
    r = os.path.join(SALIDA, f"{nombre}.{FORMATO}")
    df.to_parquet(r, index=False) if FORMATO == "parquet" else df.to_csv(r, index=False)


def partir_escenarios(t):
    """Reparte los escenarios 60/20/20 estratificando por grupo y por tipo de dia (quincena o normal),
    para que los tres conjuntos tengan una mezcla parecida. Los 'no_visto' van a su propio conjunto."""
    rng = random.Random(SEMILLA)
    asignacion = {}
    esc = t.groupby("id_simulacion").agg(grupo=("grupo", "first"), quincena=("es_quincena", "max")).reset_index()
    for (grupo, _), ids in esc.groupby(["grupo", "quincena"], observed=True)["id_simulacion"]:
        ids = sorted(ids)
        if grupo == "no_visto":
            asignacion.update({i: "no_visto" for i in ids})
            continue
        rng.shuffle(ids)
        n = len(ids)
        n_ent = round(n * PROPORCIONES["entrenamiento"])
        n_val = round(n * PROPORCIONES["validacion"])
        for k, i in enumerate(ids):
            asignacion[i] = "entrenamiento" if k < n_ent else "validacion" if k < n_ent + n_val else "prueba"
    return asignacion


def main():
    t = leer("telemetria_minuto")
    t["conjunto"] = t["id_simulacion"].map(partir_escenarios(t))
    conjuntos = ["entrenamiento", "validacion", "prueba", "no_visto"]

    # Control de fuga: ningun escenario puede estar en dos conjuntos
    cruce = t.groupby("id_simulacion")["conjunto"].nunique().max()
    assert cruce == 1, "Fuga de datos: un escenario quedo en mas de un conjunto"

    # Escalador ajustado solo con entrenamiento (se usa en la regresion logistica; los arboles no lo necesitan)
    ent = t[t["conjunto"] == "entrenamiento"]
    escalador = StandardScaler().fit(ent[VARIABLES])
    os.makedirs(ARTEFACTOS, exist_ok=True)
    joblib.dump(escalador, os.path.join(ARTEFACTOS, "escalador.joblib"))

    columnas = IDENTIFICADORES + VARIABLES + [OBJETIVO]
    for c in conjuntos:
        escribir(t.loc[t["conjunto"] == c, columnas].reset_index(drop=True), c)

    # Pesos por clase para compensar el desbalance (calculados con entrenamiento)
    pesos = compute_class_weight("balanced", classes=np.array([0, 1]), y=ent[OBJETIVO].astype(int))
    pesos = {0: round(float(pesos[0]), 4), 1: round(float(pesos[1]), 4)}

    resumen = (t.groupby("conjunto")
               .agg(escenarios=("id_simulacion", "nunique"), filas=("minuto", "size"),
                    pct_incidente=(OBJETIVO, "mean"), pct_incidente_5min=("incidente_5min", "mean"),
                    pct_quincena=("es_quincena", "mean"))
               .reindex(conjuntos))
    for c in ["pct_incidente", "pct_incidente_5min", "pct_quincena"]:
        resumen[c] = (100 * resumen[c]).round(2)
    fallas = (t[t["id_falla"] > 0].drop_duplicates(["id_simulacion", "id_falla"])
              .pivot_table(index="conjunto", columns="tipo_falla", values="id_falla", aggfunc="count", fill_value=0,
                           observed=True).reindex(conjuntos).fillna(0).astype(int))

    with open(os.path.join(ARTEFACTOS, "particion.json"), "w", encoding="utf-8") as fh:
        json.dump({
            "semilla": SEMILLA, "criterio": "escenarios completos, estratificado por grupo y tipo de dia",
            "proporciones": PROPORCIONES, "variables": VARIABLES, "objetivo": OBJETIVO,
            "pesos_clase": pesos,
            "escenarios": {c: sorted(t.loc[t["conjunto"] == c, "id_simulacion"].unique().tolist()) for c in conjuntos},
            "escalador": {"media": dict(zip(VARIABLES, escalador.mean_.round(4).tolist())),
                          "desviacion": dict(zip(VARIABLES, escalador.scale_.round(4).tolist()))},
        }, fh, ensure_ascii=False, indent=2)

    # Grafico de evidencia
    fig, ejes = plt.subplots(1, 2, figsize=(13, 4.2))
    resumen["escenarios"].plot.bar(ax=ejes[0], color=["#2b6cb0", "#38a169", "#d69e2e", "#319795"])
    ejes[0].set_title("Escenarios por conjunto"); ejes[0].tick_params(axis="x", rotation=0)
    resumen[["pct_incidente", "pct_incidente_5min", "pct_quincena"]].plot.bar(ax=ejes[1], color=["#e53e3e", "#dd6b20", "#ecc94b"])
    ejes[1].set_title("% de minutos por conjunto"); ejes[1].tick_params(axis="x", rotation=0)
    ejes[1].legend(["incidente_actual", "incidente_5min", "quincena"])
    fig.suptitle("Particion por escenarios completos (sin fuga de datos)")
    fig.tight_layout()
    os.makedirs(os.path.join("docs", "evidencias"), exist_ok=True)
    fig.savefig(os.path.join("docs", "evidencias", "H3_01_particion.png"), dpi=120)

    print("=" * 78)
    print(" PARTICION DE LOS DATOS (por escenarios completos, semilla 42)")
    print("=" * 78)
    print(resumen.to_string())
    print("-" * 78)
    print(" Fallas por conjunto y tipo:")
    print(fallas.to_string())
    print("-" * 78)
    print(f" Control de fuga: cada escenario esta en un solo conjunto -> OK")
    print(f" Variables del primer modelo ({len(VARIABLES)}): {', '.join(VARIABLES)}")
    print(f" Escalador (StandardScaler) ajustado solo con entrenamiento -> modelos/artefactos/escalador.joblib")
    print(f" Pesos por clase (entrenamiento): normal = {pesos[0]}, incidente = {pesos[1]}")
    print(f"   -> cada minuto de incidente pesa {pesos[1] / pesos[0]:.1f} veces lo que pesa un minuto normal")
    print("-" * 78)
    print(" Archivos: datos/lake/oro/modelado/*.parquet | modelos/artefactos/particion.json | docs/evidencias/H3_01_particion.png")


if __name__ == "__main__":
    main()
