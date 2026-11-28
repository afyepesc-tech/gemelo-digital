"""Monitoreo de deriva de datos (Hito 7.3, MLOps).

Un modelo aprende la distribucion de los datos de entrenamiento. Si la plataforma cambia (mas
clientes, otra version del codigo, otro banco), los datos se mueven y el modelo puede fallar sin
avisar. Aqui se mide ese movimiento con el PSI (Population Stability Index) de cada variable:

    PSI = suma sobre los deciles de (p_actual - p_ref) * ln(p_actual / p_ref)

Reglas usuales: PSI < 0,10 estable | 0,10 - 0,25 deriva moderada (vigilar) | > 0,25 deriva fuerte (reentrenar).

Uso (desde la raiz del proyecto):
    python -m modelos.deriva
Salida: modelos/resultados/h7_deriva.json y docs/evidencias/H7_04_deriva_psi.png
"""
import json
import os

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from modelos.metricas import alertas, metricas_evento
from modelos.variables_temporales import construir

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELADO = os.path.join(RAIZ, "datos", "lake", "oro", "modelado")
VARIABLES = ["solicitudes_por_min", "latencia_media", "latencia_p95", "latencia_desv", "tasa_error",
             "longitud_cola", "uso_conexiones_bd"]
LIMITES = (0.10, 0.25)


def psi(ref, act, bins=10):
    """PSI con cortes en los deciles de la referencia (los valores repetidos se agrupan)."""
    ref, act = np.asarray(ref, float), np.asarray(act, float)
    cortes = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    if len(cortes) < 3:                       # variable casi constante (p. ej. cola en 0): se usa 0 vs > 0
        cortes = np.array([-np.inf, 1e-9, np.inf])
    else:
        cortes[0], cortes[-1] = -np.inf, np.inf
    p = np.histogram(ref, cortes)[0] / len(ref)
    q = np.histogram(act, cortes)[0] / len(act)
    p, q = np.clip(p, 1e-4, None), np.clip(q, 1e-4, None)
    return float(np.sum((q - p) * np.log(q / p)))


def nivel(x):
    return "estable" if x < LIMITES[0] else ("moderada" if x < LIMITES[1] else "fuerte")


def cargar(conj):
    return pd.read_parquet(os.path.join(MODELADO, f"{conj}.parquet")).sort_values(["id_simulacion", "minuto"]).reset_index(drop=True)


def crecimiento(df, demanda=1.3, latencia=1.15):
    """Escenario hipotetico: la plataforma crece un 30 % y todo responde un 15 % mas lento."""
    d = df.copy()
    d["solicitudes_por_min"] = (d["solicitudes_por_min"] * demanda).round()
    for c in ["latencia_media", "latencia_p95", "latencia_desv"]:
        d[c] = d[c] * latencia
    return d


def evaluar_deteccion(df):
    art = joblib.load(os.path.join(RAIZ, "modelos", "artefactos", "modelo_deteccion_temporal.joblib"))
    t = construir(df)
    s = art["modelo"].predict_proba(t[art["variables"]])[:, 1]
    m = metricas_evento(t, alertas(t, s >= art["umbral"]))
    return {k: (round(float(v), 4) if isinstance(v, float) else v) for k, v in m.items()}


def main():
    ref = cargar("entrenamiento")
    conjuntos = {"validacion": cargar("validacion"), "prueba": cargar("prueba"), "no_visto": cargar("no_visto")}
    prueba = conjuntos["prueba"]
    conjuntos["prueba + crecimiento 30 %"] = crecimiento(prueba)

    # Para no confundir deriva con incidentes, el PSI se mide sobre minutos sin incidente
    normal = lambda d: d[(d["incidente_actual"] == 0) & (d["incidente_5min"] == 0)]
    tabla = pd.DataFrame({n: {v: psi(normal(ref)[v], normal(d)[v]) for v in VARIABLES} for n, d in conjuntos.items()})
    print("PSI frente a entrenamiento (minutos sin incidente):")
    print(tabla.round(3).to_string())

    print("\nDeteccion temporal en prueba, sin y con el crecimiento de la plataforma:")
    efecto = {"prueba": evaluar_deteccion(prueba), "prueba + crecimiento 30 %": evaluar_deteccion(conjuntos["prueba + crecimiento 30 %"])}
    print(pd.DataFrame(efecto).T[["recall_incidentes", "mttd_min", "falsas_alarmas_dia"]].to_string())

    # Figura
    fig, ax = plt.subplots(figsize=(9, 4.2))
    datos = tabla.T
    im = ax.imshow(datos.values, cmap="Blues", vmin=0, vmax=max(0.5, float(datos.values.max())), aspect="auto")
    ax.set_xticks(range(len(VARIABLES)), VARIABLES, rotation=30, ha="right", fontsize=9)
    ax.set_yticks(range(len(datos.index)), datos.index, fontsize=9)
    for i in range(datos.shape[0]):
        for j in range(datos.shape[1]):
            x = datos.values[i, j]
            ax.text(j, i, f"{x:.2f}\n{nivel(x)}", ha="center", va="center", fontsize=7.5,
                    color="white" if x > 0.3 else "#0b0b0b")
    ax.set_title("Deriva de datos (PSI) frente a entrenamiento · < 0,10 estable · 0,10–0,25 moderada · > 0,25 fuerte", fontsize=10)
    fig.colorbar(im, ax=ax, fraction=0.03)
    fig.tight_layout()
    ruta_fig = os.path.join(RAIZ, "docs", "evidencias", "H7_04_deriva_psi.png")
    fig.savefig(ruta_fig, dpi=130, bbox_inches="tight")

    salida = {"metodo": "PSI con deciles de entrenamiento, minutos sin incidente", "limites": {"moderada": LIMITES[0], "fuerte": LIMITES[1]},
              "psi": tabla.round(4).to_dict(), "nivel": tabla.map(nivel).to_dict(),
              "escenario_crecimiento": {"demanda": 1.3, "latencia": 1.15}, "efecto_en_deteccion": efecto}
    with open(os.path.join(RAIZ, "modelos", "resultados", "h7_deriva.json"), "w", encoding="utf-8") as fh:
        json.dump(salida, fh, ensure_ascii=False, indent=2)
    print(f"\nGuardado: modelos/resultados/h7_deriva.json y {ruta_fig}")


if __name__ == "__main__":
    main()
